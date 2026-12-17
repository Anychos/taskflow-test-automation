import pytest

from tests.ai_mobile.conftest import visible


@pytest.mark.parametrize(
    "title",
    [
        pytest.param("", marks=pytest.mark.ai_mobile("S06"), id="empty_title"),
        pytest.param(
            "Long title " + "a" * 90,
            marks=pytest.mark.ai_mobile("S07"),
            id="title_over_limit",
        ),
    ],
)
def test_ai_reject_invalid_title(ai_case, logged_in_driver, task_state, title):
    before = task_state.snapshot()
    visible(logged_in_driver, "dashboard_create_task_button").click()

    def verify(guard):
        assert guard.submitted_titles == [title], (
            "Expected a Save task attempt with the requested invalid title"
        )
        error = (
            guard.validation_message
            or visible(logged_in_driver, "task_form_error").text
        )
        assert error == "Invalid request data"
        assert task_state.snapshot() == before, "Invalid title changed stored tasks"
        return {
            "submitted_title_length": len(title),
            "validation_message": error,
            "tasks_unchanged": True,
        }

    instruction = (
        f'Type this exact title: "{title}".'
        if title
        else "Leave Title completely empty."
    )
    ai_case(
        f"In the open TaskFlow form, {instruction} Dismiss the keyboard if needed and tap Save task once. "
        "Report complete as soon as the red Invalid request data message appears. "
        "Keep the title as entered even if its beginning is hidden by the horizontally scrolling field.",
        verify,
        observe_validation=True,
    )
