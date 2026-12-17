import base64
import hashlib
import os
from dataclasses import dataclass
from pathlib import Path
from time import monotonic, sleep

import httpx
from dotenv import dotenv_values
from jinja2 import Environment, FileSystemLoader, StrictUndefined

from src.ai_agent.config import LLMSettings

PROMPT_REVISION = "10b3805cc757ef19731e23f92840a13665e3ce9e"
PROMPT_DIR = Path(__file__).with_name("prompts")


class InferenceError(RuntimeError):
    def __init__(self, message: str, retries: int = 0):
        super().__init__(message)
        self.retries = retries


class DeadlineExceeded(RuntimeError):
    pass


def remaining(deadline: float) -> float:
    seconds = deadline - monotonic()
    if seconds <= 0:
        raise DeadlineExceeded("Scenario deadline expired")
    return seconds


@dataclass(frozen=True)
class Inference:
    content: str
    latency_seconds: float
    retries: int = 0
    usage: dict | None = None
    tokens_per_second: float | None = None
    ttft_seconds: float | None = None
    finish_reason: str | None = None


def sico_key() -> str | None:
    local = dotenv_values(".env", interpolate=False)
    return (
        os.getenv("SICO_API_KEY")
        or local.get("SICO_API_KEY")
        or os.getenv("OPENAI_API_KEY")
        or local.get("OPENAI_API_KEY")
    )


class SicoClient:
    def __init__(self, settings: LLMSettings, scale: int, client: httpx.Client):
        self.settings = settings
        self.client = client
        self.model_id = settings.model_id
        self.quant: str | None = None
        self.prompt_sha256 = hashlib.sha256(
            (PROMPT_DIR / "system.j2").read_bytes()
            + (PROMPT_DIR / "user.j2").read_bytes()
        ).hexdigest()
        templates = Environment(
            loader=FileSystemLoader(PROMPT_DIR),
            undefined=StrictUndefined,
            autoescape=False,
        )
        self.system_prompt = (
            templates.get_template("system.j2").module.system_prompt(scale).strip()
        )
        self.user_prompt = templates.get_template("user.j2").module.user_prompt
        if not self.system_prompt:
            raise InferenceError("Empty Sico system prompt")

    def resolve_model(self) -> None:
        try:
            response = self.client.get("models", timeout=self.settings.timeout_seconds)
            response.raise_for_status()
            models = response.json()["data"]
            if not isinstance(models, list):
                raise TypeError
            if self.model_id == "auto":
                if len(models) != 1:
                    raise InferenceError(
                        "Set an explicit model ID when /models does not list exactly one model"
                    )
                self.model_id = models[0]["id"]
            match = next(
                (model for model in models if model["id"] == self.model_id), None
            )
            if match is None:
                raise InferenceError("Configured model ID is absent from /models")
            if match.get("loaded") is False:
                raise InferenceError(
                    "Load the configured model in the local server before running"
                )
            self.quant = match.get("quant")
        except httpx.HTTPStatusError as error:
            raise InferenceError(
                f"Model discovery HTTP {error.response.status_code}"
            ) from error
        except (httpx.RequestError, KeyError, TypeError, ValueError) as error:
            raise InferenceError("Cannot read the model list") from error

    def predict(
        self, task: str, history: list[str], png: bytes, deadline: float
    ) -> Inference:
        image = base64.b64encode(png).decode("ascii")
        body = {
            "model": self.model_id,
            "temperature": self.settings.temperature,
            "max_tokens": self.settings.max_tokens,
            "messages": [
                {"role": "system", "content": self.system_prompt},
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": self.user_prompt(task, history).strip(),
                        },
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/png;base64,{image}"},
                        },
                    ],
                },
            ],
        }
        started = monotonic()
        for attempt in range(self.settings.max_retries + 1):
            timeout = min(self.settings.timeout_seconds, remaining(deadline))
            try:
                response = self.client.post(
                    "chat/completions", json=body, timeout=timeout
                )
                code = response.status_code
                if 200 <= code < 300:
                    remaining(deadline)
                    return self._result(response, monotonic() - started, attempt)
                message = self._error_message(response)
                retryable = code == 429 or code >= 500
            except httpx.RequestError as error:
                message = f"Sico transport error ({type(error).__name__})"
                retryable = isinstance(
                    error, (httpx.TimeoutException, httpx.NetworkError)
                )
            if not retryable or attempt == self.settings.max_retries:
                raise InferenceError(message, attempt)
            sleep(min(0.25 * (attempt + 1), remaining(deadline)))
        raise AssertionError("Inference retry loop did not return")

    @staticmethod
    def _error_message(response: httpx.Response) -> str:
        message = f"Sico chat/completions HTTP {response.status_code}"
        if response.status_code not in {400, 413, 422}:
            return message
        try:
            description = str(response.json()["error"]["message"]).lower()
        except (KeyError, TypeError, ValueError):
            return message
        if "context" in description and any(
            word in description for word in ("length", "limit", "exceed")
        ):
            return f"{message} (context limit)"
        if any(word in description for word in ("vision", "multimodal", "image")):
            return f"{message} (visual input rejected)"
        if "no model loaded" in description:
            return f"{message} (load the model in the local server)"
        return message

    @staticmethod
    def _result(response: httpx.Response, elapsed: float, retries: int) -> Inference:
        try:
            payload = response.json()
            choice = payload["choices"][0]
            content = choice["message"]["content"]
            if not isinstance(content, str) or not content.strip():
                raise ValueError
            usage = payload.get("usage")
            timings = payload.get("timings")
            rate = (
                timings.get("predicted_per_second")
                if isinstance(timings, dict)
                else None
            )
            finish_reason = choice.get("finish_reason")
            return Inference(
                content,
                elapsed,
                retries,
                usage if isinstance(usage, dict) else None,
                rate if type(rate) in (float, int) else None,
                finish_reason=finish_reason if isinstance(finish_reason, str) else None,
            )
        except (KeyError, IndexError, TypeError, ValueError, AttributeError) as error:
            raise InferenceError(
                "Sico response has no usable message content", retries
            ) from error
