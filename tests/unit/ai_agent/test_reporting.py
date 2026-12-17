import json

import pytest

pytest.importorskip("PIL")
pytest.importorskip("jinja2")

from src.ai_agent.reporting import AgentResult, Recorder, Redactor, write_suite_summary


def test_redacts_sensitive_data_from_local_artifacts(tmp_path):
    recorder = Recorder(
        tmp_path, False, Redactor(("fixture-secret", "test@example.org"))
    )
    recorder.manifest({"task": "test@example.org"})
    recorder.record(
        {"step_id": 1, "outcome": "done", "raw": "Bearer token123\nfixture-secret"},
        None,
        None,
    )
    recorder.finish(AgentResult("complete", "complete", "PASS", {"passed": True}, {}))
    recorder.diagnostics('password="something_private"')
    saved = "\n".join(path.read_text(encoding="utf-8") for path in tmp_path.iterdir())
    for secret in (
        "fixture-secret",
        "test@example.org",
        "token123",
        "something_private",
    ):
        assert secret not in saved
    assert "[REDACTED]" in saved
    assert not (tmp_path / "screenshots").exists()


def test_summary_uses_planned_denominator_and_keeps_infra(tmp_path):
    write_suite_summary(
        tmp_path,
        [
            {
                "scenario_id": "S01",
                "terminal_reason": "infeasible",
                "business_passed": True,
                "agent_complete": False,
            },
            {"scenario_id": "S02", "pytest_outcome": "failed", "infra_error": True},
        ],
    )
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["task_success_rate"] == 0.5
    assert summary["agent_completion_rate"] == 0
    assert summary["agreement"] == 0
    assert (
        summary["planned"] == 2
        and summary["started"] == 1
        and summary["infra_errors"] == 1
    )
    assert "S02" in (tmp_path / "summary.csv").read_text(encoding="utf-8")
