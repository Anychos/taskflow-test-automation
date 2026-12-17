import pytest

from tests.ai_mobile.conftest import replace_field, unique_title, visible


def open_seeded_task(driver, task):
    # Refresh the dashboard after creating the API precondition.
    driver.execute_script(
        "mobile: scrollGesture",
        {
            "elementId": visible(driver, "dashboard_task_list").id,
            "direction": "up",
            "percent": 0.65,
        },
    )
    try:
        visible(driver, f"task_item_{task.id}", timeout=3).click()
    except AssertionError:
        replace_field(driver, "dashboard_search_input", task.title)
        if driver.is_keyboard_shown():
            driver.hide_keyboard()
        visible(driver, f"task_item_{task.id}").click()
    assert visible(driver, "task_details_title").text == task.title


def verify_update(task_state, before, key, expected):
    after = task_state.snapshot()
    assert after.keys() == before.keys(), "Task IDs changed during edit"
    assert {task_id: task for task_id, task in after.items() if task_id != key} == {
        task_id: task for task_id, task in before.items() if task_id != key
    }
    old, new = before[key], after[key]
    for field, value in expected.items():
        assert getattr(new, field) == value, f"Unexpected {field} after edit"
    exclude = set(expected) | {"updated_at"}
    assert new.model_dump(exclude=exclude) == old.model_dump(exclude=exclude)
    assert new.updated_at >= old.updated_at
    return {"task_id": str(key), **expected, "other_fields_preserved": True}


@pytest.mark.ai_mobile("S03")
def test_ai_update_task_status(ai_case, logged_in_driver, task_state):
    task = task_state.create(unique_title())
    before = task_state.snapshot()
    open_seeded_task(logged_in_driver, task)

    ai_case(
        f'Edit the open task "{task.title}" and change its status from To do to In progress. '
        "Save the changes. Keep the title, description and due date as they are.",
        lambda _guard: verify_update(
            task_state, before, task.id, {"status": "in_progress"}
        ),
    )


@pytest.mark.ai_mobile("S04")
def test_ai_edit_task_fields(ai_case, logged_in_driver, task_state):
    task = task_state.create(unique_title())
    before = task_state.snapshot()
    open_seeded_task(logged_in_driver, task)
    title = unique_title()
    description = "Revised test description"

    ai_case(
        f'Replace the title of the open task with "{title}" and the description with '
        f'"{description}". Select all existing text before replacing it. Save the changes.',
        lambda _guard: verify_update(
            task_state, before, task.id, {"title": title, "description": description}
        ),
    )


@pytest.mark.ai_mobile("S05")
def test_ai_delete_prepared_task(ai_case, logged_in_driver, task_state):
    target = task_state.create(unique_title())
    task_state.create(unique_title())
    before = task_state.snapshot()
    open_seeded_task(logged_in_driver, target)

    def verify(_guard):
        assert task_state.snapshot() == {
            key: value for key, value in before.items() if key != target.id
        }
        response = task_state.client.get_task_api(target.id)
        assert response.status_code == 404
        return {"deleted_task_id": str(target.id), "other_tasks_unchanged": True}

    ai_case(
        f'Delete only the open task "{target.title}". Use Delete on this task detail screen, '
        "confirm in the dialog and finish on the dashboard.",
        verify,
        target_to_delete=target.title,
    )
