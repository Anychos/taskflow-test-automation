import logging
import os
from urllib.parse import urlsplit

logger = logging.getLogger(__name__)


class LangfuseRun:
    def __init__(self, enabled: bool, metadata: dict):
        self.client = None
        self.root = None
        if enabled:
            try:
                from langfuse import Langfuse

                host = os.getenv("LANGFUSE_BASE_URL") or os.getenv(
                    "LANGFUSE_HOST", "http://127.0.0.1:3000"
                )
                endpoint = urlsplit(host)
                if (
                    endpoint.hostname not in {"localhost", "127.0.0.1", "::1"}
                    or endpoint.scheme not in {"http", "https"}
                    or any(
                        (
                            endpoint.username,
                            endpoint.password,
                            endpoint.query,
                            endpoint.fragment,
                        )
                    )
                ):
                    raise ValueError("Expected local Langfuse")
                self.client = Langfuse(
                    base_url=host,
                    public_key=os.environ["LANGFUSE_PUBLIC_KEY"],
                    secret_key=os.environ["LANGFUSE_SECRET_KEY"],
                    timeout=2,
                )
                self.root = self.client.start_observation(
                    name="ai-mobile", metadata=metadata
                )
            except Exception as error:  # noqa: BLE001 - optional SDK setup must fail open
                logger.warning("Langfuse setup unavailable (%s)", type(error).__name__)

    def step(self, step: dict) -> None:
        if self.root is None:
            return
        try:
            if step.get("llm_seconds") is not None:
                usage = step.get("usage") or {}
                token_counts = {
                    target: usage[source]
                    for target, source in (
                        ("input", "prompt_tokens"),
                        ("output", "completion_tokens"),
                        ("total", "total_tokens"),
                    )
                    if isinstance(usage.get(source), int)
                }
                inference = self.root.start_observation(
                    name="sico-inference",
                    as_type="generation",
                    model=step["model_id"],
                    usage_details=token_counts or None,
                    metadata={
                        "step": step["step_id"],
                        "parsed": step.get("parsed"),
                        "outcome": step["outcome"],
                        "elapsed_seconds": step["llm_seconds"],
                    },
                )
                inference.end()
            if step.get("appium_seconds") is not None:
                action = self.root.start_observation(
                    name="appium-action",
                    metadata={
                        "step": step["step_id"],
                        "action_type": step["action"]["action_type"],
                        "outcome": step["outcome"],
                        "elapsed_seconds": step["appium_seconds"],
                    },
                )
                action.end()
        except Exception as error:  # noqa: BLE001 - isolate optional SDK failures
            logger.warning("Langfuse step unavailable (%s)", type(error).__name__)

    def finish(
        self, scores: dict[str, float | None], outcome: str, reason: str
    ) -> None:
        if self.root is None:
            return
        try:
            self.root.update(output={"outcome": outcome, "terminal_reason": reason})
            for name, score in scores.items():
                if score is not None:
                    self.client.create_score(
                        trace_id=self.root.trace_id, name=name, value=score
                    )
            self.root.end()
            self.client.flush()
        except Exception as error:  # noqa: BLE001 - isolate optional SDK failures
            logger.warning("Langfuse finish unavailable (%s)", type(error).__name__)
