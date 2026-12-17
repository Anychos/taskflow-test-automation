import os
from pathlib import Path
from typing import Annotated

from pydantic import (
    AfterValidator,
    BaseModel,
    Field,
    HttpUrl,
    PositiveFloat,
    PositiveInt,
)
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    TomlConfigSettingsSource,
)


def require_loopback(url: HttpUrl) -> HttpUrl:
    if url.host not in {"localhost", "127.0.0.1", "[::1]"}:
        raise ValueError("Expected a loopback URL")
    if url.username or url.password or url.query or url.fragment:
        raise ValueError("Service URLs cannot contain credentials, query or fragment")
    return url


LocalUrl = Annotated[HttpUrl, AfterValidator(require_loopback)]


class LLMSettings(BaseModel):
    base_url: LocalUrl = HttpUrl("http://127.0.0.1:10088/v1")
    model_id: str = Field(default="Xylolabs/Sico-GUI-4B-GGUF", min_length=1)
    temperature: float = Field(default=0, ge=0, le=2)
    max_tokens: PositiveInt = 1024
    timeout_seconds: PositiveFloat = 90
    max_retries: int = Field(default=1, ge=0, le=4)


class AppiumSettings(BaseModel):
    server_url: LocalUrl = HttpUrl("http://127.0.0.1:4723")
    device_udid: str = Field(default="emulator-5554", pattern=r"^emulator-\d+$")
    app_package: str = Field(default="com.taskflow.app", min_length=1)
    app_activity: str = Field(default="com.taskflow.app.MainActivity", min_length=1)
    command_timeout_seconds: PositiveFloat = 15
    settle_timeout_seconds: PositiveFloat = 3
    poll_interval_seconds: PositiveFloat = 0.35


class AgentSettings(BaseModel):
    max_steps: PositiveInt = 30
    max_duration_seconds: PositiveFloat = 300
    max_consecutive_invalid_actions: PositiveInt = 2
    max_repeated_actions: PositiveInt = 3
    history_steps: PositiveInt = 10
    coordinate_scale: PositiveInt = 1000
    allow_home: bool = False
    allow_external_packages: bool = False


class TargetSettings(BaseModel):
    host_api_url: LocalUrl = HttpUrl("http://localhost:18080")
    device_api_url: HttpUrl = HttpUrl("http://10.0.2.2:18080/")
    origin: LocalUrl = HttpUrl("http://localhost:5173")


class ReportingSettings(BaseModel):
    artifacts_dir: Path = Path("artifacts/ai_mobile")
    save_screenshots: bool = True
    langfuse_enabled: bool = False


class MobileSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AI_MOBILE_",
        env_file=".env",
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        extra="ignore",
    )

    llm: LLMSettings = Field(default_factory=LLMSettings)
    appium: AppiumSettings = Field(default_factory=AppiumSettings)
    agent: AgentSettings = Field(default_factory=AgentSettings)
    target: TargetSettings = Field(default_factory=TargetSettings)
    reporting: ReportingSettings = Field(default_factory=ReportingSettings)

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        path = os.getenv("AI_MOBILE_CONFIG")
        if path:
            config = Path(path)
            if not config.is_file():
                raise ValueError(f"AI_MOBILE_CONFIG file not found: {config}")
            return (
                init_settings,
                env_settings,
                TomlConfigSettingsSource(settings_cls, toml_file=config),
                dotenv_settings,
            )
        return init_settings, env_settings, dotenv_settings
