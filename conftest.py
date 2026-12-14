import json
import os
import platform
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from src.api.config import settings

pytest_plugins = [
    "src.api.fixtures.auth",
    "src.api.fixtures.tasks",
    "src.ui.fixtures.browser",
    "src.ui.fixtures.pages",
    "src.api.fixtures.notifications",
]


def report_url(url: str) -> str:
    parts = urlsplit(url)
    return parts._replace(
        netloc=parts.netloc.rsplit("@", 1)[-1], query="", fragment=""
    ).geturl()


def pytest_sessionfinish(session: pytest.Session) -> None:
    config = session.config
    report_dir = config.getoption("allure_report_dir", default=None)
    if not report_dir or config.getoption("collectonly") or not session.items:
        return

    frontend_url = config.getoption("base_url", default=None)
    environment = {
        "Backend URL": report_url(settings.http_client.url),
        "Frontend URL": report_url(frontend_url) if frontend_url else "Not configured",
        "OS": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "Python": platform.python_version(),
        "pytest": pytest.__version__,
        "API timeout": f"{settings.http_client.timeout} s",
        "Run source": (
            "GitHub Actions" if os.getenv("GITHUB_ACTIONS") == "true" else "Local"
        ),
    }
    if any(item.get_closest_marker("ui") for item in session.items):
        environment["Browser"] = ", ".join(config.getoption("browser") or ["chromium"])
        environment["Browser mode"] = (
            "headed" if config.getoption("headed") else "headless"
        )

    # Java properties use escaped spaces in keys and Unicode escapes in values.
    lines = [
        key.replace(" ", "\\ ") + "=" + json.dumps(value, ensure_ascii=True)[1:-1]
        for key, value in environment.items()
    ]
    (Path(report_dir) / "environment.properties").write_text(
        "\n".join(lines) + "\n", encoding="ascii"
    )
