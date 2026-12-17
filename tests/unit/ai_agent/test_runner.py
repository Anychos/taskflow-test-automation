from unittest.mock import Mock

import pytest

pytest.importorskip("PIL")
pytest.importorskip("jinja2")

from src.ai_agent.action_policy import Bounds, Geometry
from src.ai_agent.appium_executor import Frame
from src.ai_agent.config import AgentSettings
from src.ai_agent.langfuse_integration import LangfuseRun
from src.ai_agent.reporting import Recorder, Redactor
from src.ai_agent.runner import AgentRunner
from src.ai_agent.sico_client import DeadlineExceeded, Inference

CLICK = '<summary>Tap.</summary><tool_call>{"action_type":"click","coordinate":[500,500]}</tool_call>'
COMPLETE = '<tool_call>{"action_type":"status","goal_status":"complete"}</tool_call>'
INFEASIBLE = (
    '<tool_call>{"action_type":"status","goal_status":"infeasible"}</tool_call>'
)


def runner_at(tmp_path, responses, **limits):
    full = Bounds(0, 0, 480, 800)
    frame = Frame(
        b"png",
        Geometry((480, 800), full, full, "PORTRAIT"),
        "com.taskflow.app",
        b"state",
    )
    executor = Mock()
    executor.capture.return_value = frame
    executor.settle.return_value = frame
    client = Mock(model_id="fake")
    client.predict.side_effect = [
        Inference(raw, 0.1) if isinstance(raw, str) else raw for raw in responses
    ]
    runner = AgentRunner(
        AgentSettings(**limits),
        client,
        executor,
        Recorder(tmp_path, False, Redactor()),
        LangfuseRun(False, {}),
    )
    return runner, executor, client


def test_invalid_response_regenerates_without_touch(tmp_path):
    runner, executor, client = runner_at(tmp_path, ["truncated", CLICK, COMPLETE])
    result = runner.run("Open form", lambda: {"visible": True})
    executor.execute.assert_called_once()
    assert client.predict.call_count == 3
    assert result.metrics["parse_retries"] == 1
    assert result.metrics["valid_responses"] == 2
    assert result.outcome == "PASS"


def test_invalid_limit_prevents_all_actions(tmp_path):
    runner, executor, _ = runner_at(tmp_path, ["invalid", "still invalid"])
    result = runner.run("Click", dict)
    assert result.terminal_reason == "invalid_output"
    executor.execute.assert_not_called()


def test_truncated_output_never_executes_a_gesture(tmp_path):
    runner, executor, _ = runner_at(
        tmp_path, [Inference(CLICK, 0.1, finish_reason="length"), COMPLETE]
    )
    result = runner.run("Open form", dict)
    assert result.terminal_reason == "complete"
    assert result.metrics["valid_responses"] == 1
    executor.execute.assert_not_called()


def test_complete_does_not_override_verification(tmp_path):
    runner, _, _ = runner_at(tmp_path, [COMPLETE])

    def verify():
        raise AssertionError("Expected a new task")

    result = runner.run("Create a task", verify)
    assert result.agent_claim == "complete"
    assert result.outcome == "FAIL"
    assert result.failure_source == "verification"


def test_infeasible_and_business_success_are_separate(tmp_path):
    runner, executor, _ = runner_at(tmp_path, [INFEASIBLE])
    result = runner.run("Create a task", lambda: {"found": True})
    executor.execute.assert_not_called()
    assert result.terminal_reason == "infeasible"
    assert result.agent_claim == "infeasible"
    assert result.outcome == "PASS"


def test_stops_on_repeats_without_visual_progress(tmp_path):
    runner, executor, _ = runner_at(tmp_path, [CLICK] * 4, max_repeated_actions=2)
    result = runner.run("Tap", dict)
    assert result.terminal_reason == "repeated_actions"
    assert result.metrics["repeats_without_progress"] == 2
    assert executor.execute.call_count == 3


def test_step_limit(tmp_path):
    runner, executor, _ = runner_at(tmp_path, [CLICK] * 3, max_steps=1)
    assert runner.run("Tap", dict).terminal_reason == "max_steps"
    executor.execute.assert_called_once()


def test_deadline_prevents_action(tmp_path):
    runner, executor, _ = runner_at(tmp_path, [DeadlineExceeded("expired")])
    result = runner.run("Tap", dict)
    assert result.terminal_reason == "timeout"
    executor.execute.assert_not_called()


def test_appium_timeout_runs_verifier_without_repeating_mutation(tmp_path):
    runner, executor, client = runner_at(tmp_path, [CLICK, CLICK])
    executor.execute.side_effect = TimeoutError
    verify = Mock(return_value={"created_tasks": 1})
    result = runner.run("Save", verify)
    assert result.terminal_reason == "appium_error"
    assert result.outcome == "ERROR"
    assert result.verification["passed"] is True
    verify.assert_called_once()
    client.predict.assert_called_once()
    executor.execute.assert_called_once()
