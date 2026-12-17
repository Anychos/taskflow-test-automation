import base64
import json
from io import BytesIO

import httpx
import pytest

pytest.importorskip("PIL")
pytest.importorskip("jinja2")

from PIL import Image

from src.ai_agent.action_policy import ActionPolicy
from src.ai_agent.appium_executor import AppiumExecutor
from src.ai_agent.config import AgentSettings, AppiumSettings, LLMSettings
from src.ai_agent.langfuse_integration import LangfuseRun
from src.ai_agent.reporting import Recorder, Redactor
from src.ai_agent.runner import AgentRunner
from src.ai_agent.sico_client import SicoClient


class FakeDriver:
    orientation = "PORTRAIT"
    current_package = "com.taskflow.app"

    def __init__(self):
        self.clicks = []

    def get_window_rect(self):
        return {"x": 0, "y": 0, "width": 120, "height": 200}

    def get_screenshot_as_png(self):
        image = Image.new("RGB", (120, 200), "white" if self.clicks else "black")
        output = BytesIO()
        image.save(output, "PNG")
        return output.getvalue()

    def execute_script(self, command, coords=None):
        if command == "mobile: viewportRect":
            return {"left": 0, "top": 5, "width": 120, "height": 190}
        assert command == "mobile: clickGesture"
        self.clicks.append(coords)


@pytest.mark.parametrize("business_passes", [True, False])
def test_full_cycle_with_fake_server_and_driver(tmp_path, business_passes):
    images = []
    driver = FakeDriver()
    observations = []

    def model(request):
        payload = json.loads(request.content)
        text, image = payload["messages"][1]["content"]
        png = base64.b64decode(image["image_url"]["url"].split(",", 1)[1])
        assert png == driver.get_screenshot_as_png()
        images.append(png)
        if len(images) == 1:
            raw = '<summary>Open the form.</summary><tool_call>{"action_type":"click","coordinate":[500,500]}</tool_call>'
        elif len(images) == 2:
            return httpx.Response(503)
        else:
            assert "screen_changed" in text["text"]
            raw = '<tool_call>{"action_type":"status","goal_status":"complete"}</tool_call>'
        return httpx.Response(200, json={"choices": [{"message": {"content": raw}}]})

    def verify():
        assert business_passes and driver.clicks == [{"x": 60, "y": 100}]
        return {"form_visible": True}

    with httpx.Client(
        base_url="http://localhost/v1/", transport=httpx.MockTransport(model)
    ) as http:
        settings = AgentSettings()
        client = SicoClient(LLMSettings(), settings.coordinate_scale, http)
        executor = AppiumExecutor(
            driver,
            AppiumSettings(settle_timeout_seconds=0.2, poll_interval_seconds=0.01),
            ActionPolicy(settings, driver.current_package),
        )
        recorder = Recorder(tmp_path, True, Redactor())
        runner = AgentRunner(
            settings, client, executor, recorder, LangfuseRun(False, {})
        )
        result = runner.run(
            "Open form",
            verify,
            after_action=lambda: observations.append(len(driver.clicks)),
        )

    assert len(images) == 3 and images[0] != images[1] == images[2]
    assert driver.clicks == [{"x": 60, "y": 100}]
    assert observations == [1]
    assert result.metrics["retries"] == 1
    assert result.terminal_reason == "complete"
    assert result.outcome == ("PASS" if business_passes else "FAIL")
    assert (tmp_path / "screenshots" / "step_001_after.png").is_file()
