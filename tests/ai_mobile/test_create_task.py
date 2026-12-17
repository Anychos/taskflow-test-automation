import pytest

from tests.ai_mobile.conftest import unique_title, visible


@pytest.mark.ai_mobile("S01")
def test_ai_open_create_form(ai_case, logged_in_driver, task_state):
    before = task_state.snapshot()

    def verify(_guard):
        for field in (
            "task_form",
            "task_title_input",
            "task_description_input",
            "task_status_select",
        ):
            visible(logged_in_driver, field)
        assert task_state.snapshot() == before, "Opening the form changed stored tasks"
        return {"form_visible": True, "tasks_unchanged": True}

    ai_case(
        "On the TaskFlow dashboard, open the New task form using the floating plus button. "
        "Stop when the form with Title, Description and Status is visible. Leave it empty.",
        verify,
    )


@pytest.mark.ai_mobile("S02")
def test_ai_create_task(ai_case, task_state):
    title = unique_title()
    before = task_state.snapshot()

    def verify(_guard):
        after = task_state.snapshot()
        new = [task for key, task in after.items() if key not in before]
        assert len(new) == 1, f"Expected one new task, observed {len(new)}"
        task = new[0]
        assert task.title == title
        assert task.owner_id == task_state.owner_id
        assert task.status == "todo"
        assert {key: after.get(key) for key in before} == before
        return {
            "task_id": str(task.id),
            "title": task.title,
            "status": task.status,
            "owner_verified": True,
        }

    ai_case(
        f'Create one TaskFlow task with the exact title "{title}". Keep the default To do status. '
        "Use the floating plus button, enter the title, dismiss the keyboard if needed, and tap Save task. "
        "Finish when the dashboard shows the new task.",
        verify,
    )


@pytest.mark.ai_mobile("S08")
def test_ai_create_two_different_tasks(ai_case, task_state):
    titles = {unique_title(), unique_title()}
    first, second = sorted(titles)
    before = task_state.snapshot()

    def verify(_guard):
        after = task_state.snapshot()
        new = [task for key, task in after.items() if key not in before]
        assert len(new) == 2, f"Expected two new tasks, observed {len(new)}"
        assert {task.title for task in new} == titles
        assert all(
            task.owner_id == task_state.owner_id and task.status == "todo"
            for task in new
        )
        assert {key: after.get(key) for key in before} == before
        return {"tasks": [str(task.id) for task in new], "titles": sorted(titles)}

    ai_case(
        f'Создай две задачи отдельно. Точные названия "{first}" и "{second}". '
        "Оставь статус To do. Сохрани каждую кнопкой Save task и закончи на списке задач.",
        verify,
    )
