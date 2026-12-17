from time import monotonic
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from src.ai_agent.action_policy import ActionPolicy, Bounds, Geometry, PolicyViolation
from src.ai_agent.config import AgentSettings, AppiumSettings
from src.ai_agent.schemas import InputText, Key, Tap


@pytest.mark.parametrize("size", [(480, 800), (1080, 2400), (1440, 3040)])
def test_fullscreen_mapping(size):
    width, height = size
    full = Bounds(0, 0, *size)
    geometry = Geometry(size, full, full, "PORTRAIT")
    assert geometry.pixel([0, 0], 1000) == (0, 0)
    assert geometry.pixel([1000, 1000], 1000) == (width - 1, height - 1)
    assert geometry.pixel([250, 250], 500) == (
        round((width - 1) / 2),
        round((height - 1) / 2),
    )


def test_system_bar_and_viewport_mismatch_rejected():
    viewport = Bounds(0, 40, 480, 730)
    geometry = Geometry((480, 800), Bounds(0, 0, 480, 800), viewport, "PORTRAIT")
    with pytest.raises(PolicyViolation, match="application viewport"):
        geometry.pixel([500, 10], 1000)
    with pytest.raises(PolicyViolation, match="outside the normalized"):
        geometry.pixel([1100, 500], 1000)
    wrong = Geometry((480, 800), Bounds(0, 0, 480, 790), viewport, "PORTRAIT")
    with pytest.raises(PolicyViolation, match="geometry"):
        wrong.validate()


def test_policy_denies_home_and_other_packages():
    policy = ActionPolicy(AgentSettings(), "com.taskflow.app")
    full = Bounds(0, 0, 480, 800)
    geometry = Geometry((480, 800), full, full, "PORTRAIT")
    with pytest.raises(PolicyViolation, match="Home"):
        policy.points(Key(action_type="navigate_home"), geometry)
    with pytest.raises(PolicyViolation, match="Foreground"):
        policy.check_package("com.android.launcher3")


def executor_test_setup():
    pytest.importorskip("PIL")
    pytest.importorskip("jinja2")
    from src.ai_agent.appium_executor import AppiumExecutor

    geometry = Geometry(
        (480, 800), Bounds(0, 0, 480, 800), Bounds(0, 20, 480, 750), "PORTRAIT"
    )
    driver = Mock(current_package="com.taskflow.app", orientation="PORTRAIT")
    driver.get_window_rect.return_value = {"x": 0, "y": 0, "width": 480, "height": 800}
    executor = AppiumExecutor(
        driver, AppiumSettings(), ActionPolicy(AgentSettings(), "com.taskflow.app")
    )
    return driver, executor, SimpleNamespace(geometry=geometry)


def test_unicode_only_for_focused_editable_field():
    driver, executor, frame = executor_test_setup()
    driver.switch_to.active_element.get_attribute.side_effect = {
        "className": "android.widget.EditText",
        "password": "false",
        "focused": "true",
    }.__getitem__
    viewport = {"left": 0, "top": 20, "width": 480, "height": 750}
    driver.execute_script.side_effect = [viewport, True]
    action = InputText(action_type="input_text", text="Привет 🐾")
    executor.execute(action, frame, monotonic() + 1)
    driver.execute_script.assert_called_with("mobile: type", {"text": "Привет 🐾"})

    driver.execute_script.side_effect = [viewport]
    driver.switch_to.active_element.get_attribute.side_effect = {
        "className": "android.widget.EditText",
        "password": "true",
        "focused": "true",
    }.__getitem__
    with pytest.raises(PolicyViolation, match="non-password"):
        executor.execute(action, frame, monotonic() + 1)
    driver.execute_script.assert_called_with("mobile: viewportRect")


def test_geometry_change_during_inference_prevents_tap():
    driver, executor, frame = executor_test_setup()
    driver.execute_script.return_value = {
        "left": 0,
        "top": 30,
        "width": 480,
        "height": 750,
    }
    with pytest.raises(PolicyViolation, match="changed during inference"):
        executor.execute(
            Tap(action_type="click", coordinate=[500, 500]), frame, monotonic() + 1
        )
    driver.execute_script.assert_called_once_with("mobile: viewportRect")
