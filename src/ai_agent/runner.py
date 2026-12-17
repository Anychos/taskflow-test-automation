import json
import traceback
from collections.abc import Callable
from time import monotonic

import allure

from src.ai_agent.action_parser import InvalidAction, parse_action
from src.ai_agent.action_policy import PolicyViolation
from src.ai_agent.appium_executor import AppiumExecutor, Frame
from src.ai_agent.config import AgentSettings
from src.ai_agent.langfuse_integration import LangfuseRun
from src.ai_agent.reporting import AgentResult, Recorder, now
from src.ai_agent.schemas import Action, Answer, Status
from src.ai_agent.sico_client import (
    DeadlineExceeded,
    InferenceError,
    SicoClient,
    remaining,
)

INFRA_REASONS = {"appium_error", "llm_error"}


class AgentRunner:
    def __init__(
        self,
        settings: AgentSettings,
        client: SicoClient,
        executor: AppiumExecutor,
        recorder: Recorder,
        telemetry: LangfuseRun,
    ):
        self.settings = settings
        self.client = client
        self.executor = executor
        self.recorder = recorder
        self.telemetry = telemetry

    def run(
        self,
        task: str,
        verify: Callable[[], dict],
        before_action: Callable[[Action, Frame], None] | None = None,
        after_action: Callable[[], None] | None = None,
    ) -> AgentResult:
        start = monotonic()
        deadline = start + self.settings.max_duration_seconds
        metrics = {
            "steps": 0,
            "responses": 0,
            "valid_responses": 0,
            "retries": 0,
            "parse_retries": 0,
            "actions_executed": 0,
            "execution_errors": 0,
            "repeats_without_progress": 0,
            "llm_seconds": 0.0,
            "appium_seconds": 0.0,
        }
        token_totals = dict.fromkeys(
            ("prompt_tokens", "completion_tokens", "total_tokens")
        )
        token_rates: list[float] = []
        history: list[str] = []
        consecutive_invalid = 0
        previous_no_progress = None
        repeats = 0
        reason = "max_steps"
        claim = error = None
        for step_id in range(1, self.settings.max_steps + 1):
            step = {
                "step_id": step_id,
                "started_at": now(),
                "model_id": self.client.model_id,
                "outcome": "started",
                "llm_seconds": None,
                "appium_seconds": None,
            }
            stop = False
            before = after = None
            stage = "capture"
            appium_time = monotonic()
            try:
                before = self.executor.capture(deadline)
                step["capture_seconds"] = monotonic() - appium_time
                stage = "inference"
                llm_start = monotonic()
                if consecutive_invalid:
                    metrics["parse_retries"] += 1
                inference = self.client.predict(
                    task, history[-self.settings.history_steps :], before.png, deadline
                )
                metrics["responses"] += 1
                for key in token_totals:
                    count = (inference.usage or {}).get(key)
                    if type(count) is int:
                        token_totals[key] = (token_totals[key] or 0) + count
                if inference.tokens_per_second is not None:
                    token_rates.append(inference.tokens_per_second)
                step.update(
                    raw=inference.content,
                    llm_seconds=inference.latency_seconds,
                    retries=inference.retries,
                    usage=inference.usage,
                    tokens_per_second=inference.tokens_per_second,
                    ttft_seconds=inference.ttft_seconds,
                    finish_reason=inference.finish_reason,
                )
                stage = "parse"
                if inference.finish_reason == "length":
                    raise InvalidAction("Sico output reached the token limit")
                parsed = parse_action(inference.content, self.settings.coordinate_scale)
                consecutive_invalid = 0
                metrics["valid_responses"] += 1
                action = parsed.action
                data = action.model_dump(mode="json")
                step.update(parsed=True, summary=parsed.summary, action=data)
                if isinstance(action, (Status, Answer)):
                    reason = (
                        action.goal_status if isinstance(action, Status) else "answer"
                    )
                    claim = (
                        action.goal_status
                        if isinstance(action, Status)
                        else action.text
                    )
                    step["outcome"] = reason
                    stop = True
                else:
                    stage = "action"
                    appium_time = monotonic()
                    remaining(deadline)
                    if before_action is not None:
                        before_action(action, before)
                    self.executor.execute(action, before, deadline)
                    if action.action_type != "wait":
                        metrics["actions_executed"] += 1
                    after = self.executor.settle(
                        before, deadline, waiting=action.action_type == "wait"
                    )
                    if after_action is not None:
                        after_action()
                    no_change = before.resembles(after)
                    action_key = json.dumps(data, sort_keys=True)
                    repeated = no_change and action_key == previous_no_progress
                    repeats = repeats + 1 if repeated else 0
                    previous_no_progress = action_key if no_change else None
                    metrics["repeats_without_progress"] += int(repeated)
                    step["outcome"] = (
                        "no_visual_change" if no_change else "screen_changed"
                    )
                    if repeats >= self.settings.max_repeated_actions:
                        reason, stop = "repeated_actions", True
                    if not stop:
                        summary = self.recorder.redact.text(parsed.summary)[:350]
                        history.append(
                            f"{summary or action.action_type} ({step['outcome']})"
                        )
            except InvalidAction:
                step.update(parsed=False, outcome="invalid_output")
                consecutive_invalid += 1
                stop = (
                    consecutive_invalid >= self.settings.max_consecutive_invalid_actions
                )
                if stop:
                    reason = "invalid_output"
            except (DeadlineExceeded, PolicyViolation, InferenceError) as failure:
                reason = (
                    "timeout"
                    if isinstance(failure, DeadlineExceeded)
                    else "policy_violation"
                    if isinstance(failure, PolicyViolation)
                    else "llm_error"
                )
                error = self.recorder.redact.text(str(failure))
                if stage == "inference":
                    step.update(
                        llm_seconds=monotonic() - llm_start,
                        retries=getattr(failure, "retries", 0),
                    )
                step.update(outcome=reason, error=error)
                self.recorder.diagnostics(traceback.format_exc())
                stop = True
            except Exception as failure:  # noqa: BLE001 - log unexpected driver failures as infrastructure
                error = type(failure).__name__
                reason = "llm_error" if stage == "inference" else "appium_error"
                if stage == "inference":
                    step["llm_seconds"] = monotonic() - llm_start
                step.update(outcome=reason, error=error)
                self.recorder.diagnostics(traceback.format_exc())
                stop = True
            finally:
                if stage == "action":
                    step["appium_seconds"] = monotonic() - appium_time
                    metrics["execution_errors"] += int(
                        step["outcome"]
                        in INFRA_REASONS | {"timeout", "policy_violation"}
                    )
                if stage == "capture":
                    step["capture_seconds"] = monotonic() - appium_time
                metrics["steps"] += 1
                metrics["retries"] += step.get("retries", 0)
                metrics["llm_seconds"] += step["llm_seconds"] or 0
                metrics["appium_seconds"] += (step.get("capture_seconds") or 0) + (
                    step["appium_seconds"] or 0
                )
                step["ended_at"] = now()
                self.recorder.record(step, before, after)
                self.telemetry.step(step)
            if stop:
                break

        metrics["agent_seconds"] = monotonic() - start
        try:
            with allure.step("Независимая проверка результата"):
                details = verify()
            verification = {"passed": True, "details": details}
        except AssertionError as failure:
            verification = {
                "passed": False,
                "error": self.recorder.redact.text(str(failure)),
            }
            self.recorder.diagnostics(traceback.format_exc(), append=True)
        except Exception as failure:  # noqa: BLE001 - verifier infrastructure failures still need a result
            verification = {"passed": None, "error": type(failure).__name__}
            self.recorder.diagnostics(traceback.format_exc(), append=True)
        passed = verification["passed"]
        failure_source = None
        if passed is None or reason in INFRA_REASONS:
            outcome = "ERROR"
            failure_source = "infrastructure"
        elif not passed:
            outcome = "FAIL"
            failure_source = (
                "verification" if reason in {"complete", "answer"} else "agent"
            )
        else:
            outcome = "PASS"
        metrics["total_seconds"] = monotonic() - start
        valid = (
            metrics["valid_responses"] / metrics["responses"]
            if metrics["responses"]
            else None
        )
        metrics["parse_success_rate"] = valid
        metrics.update(token_totals)
        metrics["mean_reported_tokens_per_second"] = (
            sum(token_rates) / len(token_rates) if token_rates else None
        )
        metrics["ttft_seconds"] = None
        result = AgentResult(
            reason, claim, outcome, verification, metrics, error, failure_source
        )
        self.recorder.finish(result)
        self.telemetry.finish(
            {
                "task_success": float(passed) if passed is not None else None,
                "parse_success": valid,
                "agent_completion": float(reason == "complete"),
            },
            outcome,
            reason,
        )
        return result
