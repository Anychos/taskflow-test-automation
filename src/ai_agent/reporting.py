import csv
import json
import re
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import allure

from src.ai_agent.appium_executor import Frame

SENSITIVE = re.compile(
    r"(?i)(\b(?:authorization|cookie|set-cookie|x-csrf-token)\s*[:=]\s*)[^\r\n]+"
    r"|(\b(?:bearer\s+|taskflow_session=))[^\s,;\"']+"
    r"|([\"']?(?:password|access_token|refresh_token|api_key|secret_key)[\"']?\s*[:=]\s*[\"']?)[^\s,;\"'}]+"
)


def now() -> str:
    return datetime.now(UTC).isoformat()


def write_json(path: Path, payload: Any) -> None:
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


class Redactor:
    def __init__(self, secrets: tuple[str, ...] = ()):
        self.secrets = tuple(sorted(filter(None, secrets), key=len, reverse=True))

    def text(self, value: str) -> str:
        for secret in self.secrets:
            value = value.replace(secret, "[REDACTED]")
        return SENSITIVE.sub(
            lambda match: next(part for part in match.groups() if part) + "[REDACTED]",
            value,
        )

    def clean(self, value: Any) -> Any:
        if isinstance(value, str):
            return self.text(value)
        if isinstance(value, dict):
            return {key: self.clean(item) for key, item in value.items()}
        if isinstance(value, (tuple, list)):
            return [self.clean(item) for item in value]
        return value


@dataclass(frozen=True)
class AgentResult:
    terminal_reason: str
    agent_claim: str | None
    outcome: str
    verification: dict
    metrics: dict
    error: str | None = None
    failure_source: str | None = None


class Recorder:
    def __init__(self, path: Path, save_screenshots: bool, redact: Redactor):
        self.path = path
        self.path.mkdir(parents=True, exist_ok=True)
        self.save_screenshots = save_screenshots
        self.redact = redact
        self.trajectory = self.path / "trajectory.jsonl"
        self.trajectory.touch()

    def manifest(self, details: dict) -> None:
        write_json(self.path / "manifest.json", self.redact.clean(details))

    def record(self, step: dict, before: Frame | None, after: Frame | None) -> None:
        safe = self.redact.clean(step)
        step_id = step["step_id"]
        with allure.step(f"Sico, шаг {step_id} · {step['outcome']}"):
            for name, frame in (("before", before), ("after", after)):
                if frame is None:
                    continue
                safe[name] = {
                    "package": frame.package,
                    "geometry": asdict(frame.geometry),
                }
                if self.save_screenshots:
                    relative = Path("screenshots") / f"step_{step_id:03}_{name}.png"
                    target = self.path / relative
                    target.parent.mkdir(exist_ok=True)
                    target.write_bytes(frame.png)
                    safe[name]["screenshot"] = relative.as_posix()
                    allure.attach(
                        frame.png, name=name, attachment_type=allure.attachment_type.PNG
                    )
            with self.trajectory.open("a", encoding="utf-8") as file:
                file.write(json.dumps(safe, ensure_ascii=False) + "\n")
            allure.attach(
                json.dumps(safe, ensure_ascii=False, indent=2),
                "Sico step",
                allure.attachment_type.JSON,
            )

    def finish(self, result: AgentResult) -> None:
        safe = self.redact.clean(asdict(result))
        write_json(self.path / "result.json", safe)
        allure.attach(
            json.dumps(safe, ensure_ascii=False, indent=2),
            "AI mobile result",
            allure.attachment_type.JSON,
        )

    def diagnostics(self, trace: str, *, append: bool = False) -> None:
        with (self.path / "diagnostics.txt").open(
            "a" if append else "w", encoding="utf-8"
        ) as file:
            file.write(self.redact.text(trace) + "\n")


def create_run_directory(root: Path) -> Path:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = root / f"{stamp}-{uuid4().hex[:8]}"
    path.mkdir(parents=True)
    return path


def write_suite_summary(path: Path, rows: list[dict]) -> None:
    def rate(numerator: int, denominator: int) -> float | None:
        return numerator / denominator if denominator else None

    started = [row for row in rows if row.get("terminal_reason")]
    measured = [row for row in started if row.get("business_passed") is not None]
    summary = {
        "planned": len(rows),
        "started": len(started),
        "infra_errors": sum(row.get("infra_error", False) for row in rows),
        "task_success_rate": rate(
            sum(row["business_passed"] for row in measured), len(rows)
        ),
        "agent_completion_rate": rate(
            sum(row["agent_complete"] for row in started), len(started)
        ),
        "agreement": rate(
            sum(row["agent_complete"] == row["business_passed"] for row in measured),
            len(measured),
        ),
        "scenarios": rows,
    }
    write_json(path / "summary.json", summary)
    columns = list(dict.fromkeys(key for row in rows for key in row))
    with (path / "summary.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
