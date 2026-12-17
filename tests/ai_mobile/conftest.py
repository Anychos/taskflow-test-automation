import json
import os
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest

from src.ai_agent.config import MobileSettings
from src.api.clients.tasks import TasksAPIClient
from src.api.config import settings as api_settings
from src.api.schemas.tasks import (
    BaseTaskSchema,
    CreateTaskRequestSchema,
    GetTasksQueryParamsSchema,
    GetTasksResponseSchema,
    TaskStatus,
)

RUN = pytest.StashKey[tuple[Path, dict[str, dict]]]()


def pytest_collection_finish(session):
    if os.getenv("AI_MOBILE_RUN") != "1" or session.config.getoption("collectonly"):
        return
    rows = {}
    for item in session.items:
        marker = item.get_closest_marker("ai_mobile")
        if marker is not None:
            rows[item.nodeid] = {
                "scenario_id": marker.args[0],
                "pytest_outcome": "not_run",
            }
    if rows:
        from src.ai_agent.reporting import create_run_directory

        workers = session.config.getoption("numprocesses", default=0)
        if workers or os.getenv("PYTEST_XDIST_WORKER"):
            raise pytest.UsageError(
                "AI mobile scenarios require one process and an exclusive emulator"
            )
        path = create_run_directory(MobileSettings().reporting.artifacts_dir)
        session.config.stash[RUN] = path, rows


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    report = yield
    run = item.config.stash.get(RUN, None)
    if run and item.nodeid in run[1]:
        row = run[1][item.nodeid]
        if report.when == "call" or report.failed or report.skipped:
            row["pytest_outcome"] = report.outcome
        if report.failed and report.when != "call":
            row["infra_error"] = True
        result_path = run[0] / row["scenario_id"] / "result.json"
        if report.when == "call" and result_path.is_file():
            result = json.loads(result_path.read_text(encoding="utf-8"))
            row.update(
                terminal_reason=result["terminal_reason"],
                business_passed=result["verification"]["passed"],
                agent_outcome=result["outcome"],
                agent_complete=result["terminal_reason"] == "complete",
                infra_error=result["outcome"] == "ERROR",
                failure_source=result["failure_source"],
                **result["metrics"],
            )
        elif report.failed and not result_path.is_file():
            row["infra_error"] = True
    return report


def pytest_sessionfinish(session, exitstatus):
    run = session.config.stash.get(RUN, None)
    if run:
        from src.ai_agent.reporting import write_suite_summary

        path, rows = run
        write_suite_summary(path, list(rows.values()))


@dataclass(frozen=True)
class MobileEnvironment:
    config: MobileSettings
    client: Any
    appium_version: str


@pytest.fixture(scope="session", autouse=True)
def mobile_environment() -> Iterator[MobileEnvironment]:
    if os.getenv("AI_MOBILE_RUN") != "1":
        pytest.skip(
            "Set AI_MOBILE_RUN=1 with an isolated TaskFlow stack and a dedicated Android emulator"
        )

    from src.ai_agent.sico_client import SicoClient, sico_key

    config = MobileSettings()
    target = config.target
    host = str(target.host_api_url).rstrip("/")
    if api_settings.http_client.url != host:
        pytest.fail(
            "Set the existing HTTP_CLIENT.BASE_URL to AI_MOBILE_TARGET__HOST_API_URL"
        )
    if (
        target.device_api_url.host != "10.0.2.2"
        or target.device_api_url.port != target.host_api_url.port
        or target.device_api_url.scheme != target.host_api_url.scheme
        or target.device_api_url.path != target.host_api_url.path
        or any(
            (
                target.device_api_url.username,
                target.device_api_url.password,
                target.device_api_url.query,
                target.device_api_url.fragment,
            )
        )
    ):
        pytest.fail(
            "Use the Android emulator host alias 10.0.2.2 and the same isolated API port and path"
        )
    if config.agent.allow_external_packages or config.agent.allow_home:
        pytest.fail(
            "TaskFlow live scenarios require Home and external packages to be disabled"
        )

    with httpx.Client(timeout=5, trust_env=False) as service:
        health = service.get(f"{host}/health")
        health.raise_for_status()
        appium = service.get(f"{str(config.appium.server_url).rstrip('/')}/status")
        appium.raise_for_status()
        status = appium.json()["value"]
        if not status["ready"]:
            pytest.fail("The Appium server is not ready")
    key = sico_key()
    with httpx.Client(
        base_url=f"{str(config.llm.base_url).rstrip('/')}/",
        trust_env=False,
        headers={"Authorization": f"Bearer {key}"} if key else {},
    ) as inference:
        client = SicoClient(config.llm, config.agent.coordinate_scale, inference)
        client.resolve_model()
        yield MobileEnvironment(
            config, client, status.get("build", {}).get("version", "unknown")
        )


def displayed(driver, name):
    elements = driver.find_elements("id", name)
    return next((element for element in elements if element.is_displayed()), None)


def visible(driver, name, timeout=10):
    from selenium.common.exceptions import TimeoutException
    from selenium.webdriver.support.wait import WebDriverWait

    try:
        return WebDriverWait(driver, timeout, poll_frequency=0.25).until(
            lambda _: displayed(driver, name)
        )
    except TimeoutException as error:
        raise AssertionError(f"Expected visible Android resource {name}") from error


def replace_field(driver, name: str, value: str) -> None:
    field_element = visible(driver, name)
    field_element.click()
    driver.execute_script(
        "mobile: replaceElementValue", {"elementId": field_element.id, "text": value}
    )


def wait_for_auth_screen(driver):
    from selenium.webdriver.support.wait import WebDriverWait

    return WebDriverWait(driver, 12, poll_frequency=0.25).until(
        lambda _: next(
            (
                name
                for name in ("login_screen", "dashboard_screen", "session_error_screen")
                if displayed(driver, name)
            ),
            None,
        ),
        message="TaskFlow did not finish login or session restoration",
    )


@pytest.fixture
def logged_in_driver(mobile_environment, registered_user):
    from appium import webdriver
    from appium.options.android import UiAutomator2Options
    from appium.webdriver.client_config import AppiumClientConfig

    config = mobile_environment.config
    appium = config.appium
    options = UiAutomator2Options()
    options.udid = appium.device_udid
    options.app_package = appium.app_package
    options.app_activity = appium.app_activity
    options.no_reset = True
    options.new_command_timeout = max(120, int(config.llm.timeout_seconds) + 10)
    options.set_capability("appium:settings[disableIdLocatorAutocompletion]", True)
    remote = AppiumClientConfig(
        remote_server_addr=str(appium.server_url).rstrip("/"), timeout=120
    )
    driver = webdriver.Remote(options=options, client_config=remote)
    submitted_login = False
    try:
        remote.timeout = appium.command_timeout_seconds
        driver.orientation = "PORTRAIT"
        assert wait_for_auth_screen(driver) == "login_screen", (
            "Start with TaskFlow signed out on the dedicated emulator"
        )
        visible(driver, "settings_button").click()
        if visible(driver, "settings_demo_switch").get_attribute("checked") == "true":
            visible(driver, "settings_demo_switch").click()
        replace_field(driver, "settings_api_url", str(config.target.device_api_url))
        replace_field(driver, "settings_origin", str(config.target.origin).rstrip("/"))
        if driver.is_keyboard_shown():
            driver.hide_keyboard()
        visible(driver, "settings_save_button").click()
        replace_field(driver, "login_email_input", registered_user.email)
        replace_field(driver, "login_password_input", registered_user.password)
        if driver.is_keyboard_shown():
            driver.hide_keyboard()
        submitted_login = True
        visible(driver, "login_submit_button").click()
        welcome = visible(driver, "dashboard_welcome")
        assert registered_user.email in welcome.text, (
            "Unexpected test account on Android dashboard"
        )
        assert displayed(driver, "demo_mode_indicator") is None, (
            "Expected the backend-connected app"
        )
        yield driver
    finally:
        try:
            if submitted_login:
                driver.terminate_app(appium.app_package)
                driver.activate_app(appium.app_package)
                screen = wait_for_auth_screen(driver)
                if screen == "dashboard_screen":
                    welcome = visible(driver, "dashboard_welcome")
                    assert registered_user.email in welcome.text, (
                        "Unexpected account during cleanup"
                    )
                    visible(driver, "logout_button").click()
                    visible(driver, "login_screen")
                else:
                    assert screen == "login_screen", (
                        "Could not restore the test session for sign-out"
                    )
        finally:
            driver.quit()


@dataclass
class TaskState:
    client: TasksAPIClient
    owner_id: UUID
    cleanup_ids: list[UUID]

    def snapshot(self) -> dict[UUID, BaseTaskSchema]:
        result = {}
        page = 1
        while True:
            response = self.client.get_tasks_list_api(
                GetTasksQueryParamsSchema(page=page, limit=50)
            )
            response.raise_for_status()
            tasks = GetTasksResponseSchema.model_validate_json(response.content)
            result.update((task.id, task) for task in tasks.items)
            if page >= tasks.pagination.pages:
                return result
            page += 1

    def create(
        self, title: str, status: TaskStatus = "todo", description: str = "Test setup"
    ) -> BaseTaskSchema:
        task = self.client.create_task(
            CreateTaskRequestSchema(title=title, status=status, description=description)
        )
        self.cleanup_ids.append(task.id)
        return task


@pytest.fixture
def task_state(
    tasks_client, registered_user, task_ids_to_cleanup
) -> Iterator[TaskState]:
    state = TaskState(tasks_client, registered_user.user_id, task_ids_to_cleanup)
    assert not state.snapshot(), (
        "Expected a fresh account with no tasks before the AI test"
    )
    try:
        yield state
    finally:
        # This account is owned by this test, including unexpected tasks created by the model.
        known_ids = set(task_ids_to_cleanup)
        task_ids_to_cleanup.extend(
            task_id for task_id in state.snapshot() if task_id not in known_ids
        )


def unique_title() -> str:
    return f"Sico-{uuid4().hex[:8]}"


def hit(element, x: int, y: int) -> bool:
    box = element.rect
    return (
        box["x"] <= x < box["x"] + box["width"]
        and box["y"] <= y < box["y"] + box["height"]
    )


@dataclass
class ScenarioGuard:
    driver: Any
    scale: int
    target_to_delete: str | None
    limit_to_one_save: bool = False
    submitted_titles: list[str] = field(default_factory=list)
    ready_to_confirm: bool = False
    validation_message: str | None = None

    def observe_validation(self) -> None:
        if self.submitted_titles and self.validation_message is None:
            message = displayed(self.driver, "task_form_error")
            if message:
                self.validation_message = message.text

    def __call__(self, action, frame) -> None:
        from src.ai_agent.action_policy import PolicyViolation
        from src.ai_agent.schemas import Tap

        if (
            action.action_type == "navigate_back"
            and displayed(self.driver, "dashboard_screen")
            and not self.driver.is_keyboard_shown()
            and not displayed(self.driver, "confirmation_dialog")
        ):
            raise PolicyViolation(
                "Android Back would leave TaskFlow from the dashboard"
            )

        if action.action_type in {"input_text", "keyboard_enter"}:
            focused = self.driver.switch_to.active_element.get_attribute("resourceId")
            if focused not in {
                "task_title_input",
                "task_description_input",
                "dashboard_search_input",
            }:
                raise PolicyViolation(
                    "Only task and search inputs are available to the model"
                )

        if displayed(self.driver, "confirmation_dialog"):
            if action.action_type in {"wait", "navigate_back"}:
                return
            confirm = displayed(self.driver, "task_delete_confirm_button")
            cancel = displayed(self.driver, "task_delete_cancel_button")
            if isinstance(action, Tap) and action.action_type == "click":
                x, y = frame.geometry.pixel(action.coordinate, self.scale)
                if cancel and hit(cancel, x, y):
                    self.ready_to_confirm = False
                    return
                if confirm and self.ready_to_confirm and hit(confirm, x, y):
                    self.ready_to_confirm = False
                    return
            raise PolicyViolation(
                "Deletion is allowed only for the designated test task"
            )

        self.ready_to_confirm = False
        if not isinstance(action, Tap):
            return
        x, y = frame.geometry.pixel(action.coordinate, self.scale)
        settings_button = displayed(self.driver, "settings_button")
        if settings_button and hit(settings_button, x, y):
            raise PolicyViolation("Connection settings are owned by the test fixture")
        delete = (
            displayed(self.driver, "task_delete_button")
            if self.target_to_delete
            else None
        )
        if delete and hit(delete, x, y):
            task = visible(self.driver, "task_details_title", timeout=2)
            self.ready_to_confirm = (
                task.text == self.target_to_delete and action.action_type == "click"
            )

        submit = displayed(self.driver, "task_submit_button")
        if submit and hit(submit, x, y):
            title = visible(self.driver, "task_title_input", timeout=2).text
            if title == "Title":
                title = ""
            if (
                action.action_type != "click"
                or title in self.submitted_titles
                or (self.limit_to_one_save and self.submitted_titles)
            ):
                raise PolicyViolation("Duplicate or ambiguous save gesture")
            self.submitted_titles.append(title)


@pytest.fixture
def ai_case(request, mobile_environment, logged_in_driver, registered_user):
    from src.ai_agent.action_policy import ActionPolicy
    from src.ai_agent.appium_executor import AppiumExecutor
    from src.ai_agent.langfuse_integration import LangfuseRun
    from src.ai_agent.reporting import Recorder, Redactor, now
    from src.ai_agent.runner import AgentRunner
    from src.ai_agent.sico_client import PROMPT_REVISION, sico_key

    config = mobile_environment.config
    client = mobile_environment.client
    run_dir, _ = request.config.stash[RUN]
    scenario = request.node.get_closest_marker("ai_mobile").args[0]
    driver = logged_in_driver
    package = config.appium.app_package
    build = driver.execute_script("mobile: listApps")[package]
    redactor = Redactor(
        (registered_user.password, registered_user.email, sico_key() or "")
    )
    recorder = Recorder(run_dir / scenario, config.reporting.save_screenshots, redactor)
    policy = ActionPolicy(config.agent, package)
    executor = AppiumExecutor(driver, config.appium, policy)
    identifiers = {
        "run_id": run_dir.name,
        "scenario_id": scenario,
        "model_id": client.model_id,
        "quant": client.quant,
        "prompt_revision": PROMPT_REVISION,
        "prompt_sha256": client.prompt_sha256,
    }

    def run(
        task: str,
        verify: Callable[[ScenarioGuard], dict],
        *,
        target_to_delete: str | None = None,
        observe_validation: bool = False,
    ):
        recorder.manifest(
            {
                **identifiers,
                "task": task,
                "started_at": now(),
                "settings": config.model_dump(mode="json"),
                "appium_version": mobile_environment.appium_version,
                "app_build": {
                    key: build.get(key) for key in ("versionName", "versionCode")
                },
                "device_platform_version": driver.capabilities.get("platformVersion"),
            }
        )
        guard = ScenarioGuard(
            driver,
            config.agent.coordinate_scale,
            target_to_delete,
            limit_to_one_save=observe_validation,
        )
        telemetry = LangfuseRun(config.reporting.langfuse_enabled, identifiers)
        runner = AgentRunner(config.agent, client, executor, recorder, telemetry)
        result = runner.run(
            task,
            lambda: verify(guard),
            before_action=guard,
            after_action=guard.observe_validation if observe_validation else None,
        )
        assert result.outcome == "PASS", (
            f"{result.outcome} · {result.terminal_reason} · {result.error or result.verification} · "
            f"{recorder.path}"
        )
        return result

    return run
