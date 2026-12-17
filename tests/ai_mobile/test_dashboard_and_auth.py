import pytest

from tests.ai_mobile.conftest import displayed, unique_title, visible


def dashboard_counts(driver, expected: dict[str, int]) -> dict[str, int]:
    from selenium.common.exceptions import TimeoutException
    from selenium.webdriver.support.wait import WebDriverWait

    observed: dict[str, str] = {}

    def counts_match(_):
        observed.clear()
        for kind in expected:
            element = displayed(driver, f"dashboard_{kind}_count")
            if element:
                observed[kind] = element.text
        return observed == {kind: str(count) for kind, count in expected.items()}

    try:
        WebDriverWait(driver, 10, poll_frequency=0.25).until(counts_match)
    except TimeoutException as error:
        raise AssertionError(
            f"Dashboard counts {observed} did not match {expected}"
        ) from error
    return {kind: int(value) for kind, value in observed.items()}


@pytest.mark.ai_mobile("S09")
def test_ai_dashboard_counts(ai_case, logged_in_driver, task_state):
    driver = logged_in_driver
    title = unique_title()
    before = task_state.snapshot()
    previous_counts = dashboard_counts(
        driver, {"total": len(before), "in_progress": 0, "completed": 0}
    )

    def verify(_guard):
        after = task_state.snapshot()
        new = [task for key, task in after.items() if key not in before]
        assert (
            len(new) == 1 and new[0].title == title and new[0].status == "in_progress"
        )
        assert new[0].owner_id == task_state.owner_id
        assert {key: after.get(key) for key in before} == before
        expected = {
            "total": len(after),
            "in_progress": sum(task.status == "in_progress" for task in after.values()),
            "completed": sum(task.status == "done" for task in after.values()),
        }
        actual = dashboard_counts(driver, expected)
        assert expected["total"] == previous_counts["total"] + 1
        assert expected["in_progress"] == previous_counts["in_progress"] + 1
        assert expected["completed"] == previous_counts["completed"]
        return {"previous_counts": previous_counts, "counts": actual}

    ai_case(
        f'Create a task titled "{title}" with status In progress and tap Save task. '
        "Saving returns to the dashboard automatically. Once you see the dashboard count cards, report complete. "
        "Stay on the dashboard.",
        verify,
    )


@pytest.mark.ai_mobile("S10")
def test_ai_sign_out(ai_case, logged_in_driver, mobile_environment):
    driver = logged_in_driver
    package = mobile_environment.config.appium.app_package

    def verify(_guard):
        visible(driver, "login_screen")
        visible(driver, "login_email_input")
        assert displayed(driver, "dashboard_screen") is None
        driver.terminate_app(package)
        driver.activate_app(package)
        visible(driver, "login_screen")
        assert displayed(driver, "dashboard_screen") is None
        return {"login_screen": True, "session_restored_after_relaunch": False}

    ai_case(
        "Sign out of TaskFlow using Sign out in the dashboard toolbar. Stop at the login screen.",
        verify,
    )
