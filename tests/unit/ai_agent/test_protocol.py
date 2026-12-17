import json
from time import monotonic

import httpx
import pytest
from pydantic import ValidationError

from src.ai_agent.action_parser import InvalidAction, parse_action
from src.ai_agent.config import LLMSettings, MobileSettings


def test_official_tags_and_spacing():
    raw = '<think>Observe.</think>\n<summary>Open task form.</summary>\n< tool_call >{"action_type":"click","coordinate":[500,411.5]}< /tool_call>'
    response = parse_action(raw, 1000)
    assert response.summary == "Open task form."
    assert response.action.coordinate == [500, 411.5]


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "<tool_call>{",
        '<tool_call>{"action_type":"launch"}</tool_call>',
        '<tool_call>{"action_type":"click","coordinate":[1,"2"]}</tool_call>',
        '<tool_call>{"action_type":"click","coordinate":[true,2]}</tool_call>',
        '<tool_call>{"action_type":"click","coordinate":[NaN,2]}</tool_call>',
        '<tool_call>{"action_type":"click","coordinate":[1001,2]}</tool_call>',
        '<tool_call>{"action_type":"click","coordinate":[-1,2]}</tool_call>',
        '<tool_call>{"action_type":"click","coordinate":[1,2,3]}</tool_call>',
        '<tool_call>{"action_type":"wait","action_type":"navigate_home"}</tool_call>',
        '<tool_call>{"action_type":"wait","extra":1}</tool_call>',
        '<tool_call>{"action_type":"wait"}</tool_call><tool_call>{"action_type":"wait"}</tool_call>',
        '<tool_call>{"action_type":"wait"}</tool_call> prose',
    ],
)
def test_rejects_invalid_tool_call(raw):
    with pytest.raises(InvalidAction):
        parse_action(raw, 1000)


def test_toml_and_environment_override(tmp_path, monkeypatch):
    path = tmp_path / "agent.toml"
    path.write_text(
        '[agent]\nmax_steps = 8\n[llm]\nmodel_id = "toml-model"\n', encoding="utf-8"
    )
    monkeypatch.setenv("AI_MOBILE_CONFIG", str(path))
    monkeypatch.setenv("AI_MOBILE_AGENT__MAX_STEPS", "2")
    settings = MobileSettings(_env_file=None)
    assert settings.agent.max_steps == 2
    assert settings.llm.model_id == "toml-model"


@pytest.mark.parametrize(
    "url", ["https://example.com/v1", "http://user:pass@localhost/v1"]
)
def test_llm_requires_local_credential_free_url(url):
    with pytest.raises(ValidationError):
        LLMSettings(base_url=url)


def sico(transport, **settings):
    pytest.importorskip("jinja2")
    from src.ai_agent.sico_client import SicoClient

    config = LLMSettings(**settings)
    http = httpx.Client(
        base_url=str(config.base_url) + "/", transport=httpx.MockTransport(transport)
    )
    return SicoClient(config, 1000, http), http


@pytest.mark.parametrize(("code", "calls"), [(401, 1), (404, 1), (429, 2), (503, 2)])
def test_http_retry_classification(code, calls):
    requests = []

    def fake(request):
        requests.append(request)
        return httpx.Response(code)

    client, http = sico(fake)
    from src.ai_agent.sico_client import InferenceError

    with http, pytest.raises(InferenceError, match=str(code)) as error:
        client.predict("Open form", [], b"png", monotonic() + 2)
    assert len(requests) == calls
    assert error.value.retries == calls - 1


def test_payload_uses_current_image_and_official_template():
    def fake(request):
        assert request.url.path == "/v1/chat/completions"
        body = json.loads(request.content)
        system, user = body["messages"]
        assert "<tool_call>" in system["content"]
        text, image = user["content"]
        assert "Task:\nOpen form" in text["text"]
        assert "History:\n1. First step" in text["text"]
        assert image["image_url"]["url"] == "data:image/png;base64,cG5n"
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": '<tool_call>{"action_type":"wait"}</tool_call>'
                        }
                    }
                ],
                "usage": {"prompt_tokens": 9},
            },
        )

    client, http = sico(fake)
    with http:
        result = client.predict("Open form", ["First step"], b"png", monotonic() + 2)
    assert result.usage == {"prompt_tokens": 9}
    assert result.ttft_seconds is None
    assert parse_action(result.content, 1000).action.action_type == "wait"


def test_auto_discovery_demands_unambiguous_model():
    client, http = sico(
        lambda _: httpx.Response(
            200, json={"data": [{"id": "first"}, {"id": "second"}]}
        ),
        model_id="auto",
    )
    from src.ai_agent.sico_client import InferenceError

    with http, pytest.raises(InferenceError, match="explicit model ID"):
        client.resolve_model()


@pytest.mark.parametrize(
    ("message", "failure"),
    [
        ("Maximum context length exceeded", "context limit"),
        ("Model has no vision support", "visual input rejected"),
    ],
)
def test_request_errors_identify_unsupported_input_without_leaking_server_body(
    message, failure
):
    client, http = sico(
        lambda _: httpx.Response(
            400, json={"error": {"message": f"{message}: fixture-secret"}}
        )
    )
    from src.ai_agent.sico_client import InferenceError

    with http, pytest.raises(InferenceError, match=failure) as error:
        client.predict("Tap", [], b"png", monotonic() + 2)
    assert "fixture-secret" not in str(error.value)
    assert error.value.retries == 0
