from http import HTTPStatus
from uuid import UUID

import allure
import pytest
from playwright.sync_api import expect

from src.api.fixtures.tasks import TaskFixture
from src.ui.pages.tasks_dashboard import TasksDashboardPage
from tools.allure import Epic, Feature, Story
from tools.data_generator import fake_en
from tools.routes import APIRoute


@pytest.mark.ui
@pytest.mark.tasks
@pytest.mark.regression
@allure.epic(Epic.UI)
@allure.feature(Feature.TASKS)
class TestTasksUI:
    @pytest.mark.smoke
    @allure.story(Story.TASKS_CREATE)
    @allure.title("Создание задачи через UI")
    @allure.severity(allure.severity_level.CRITICAL)
    def test_create_task(
        self, dashboard_page: TasksDashboardPage, task_ids_to_cleanup: list[UUID]
    ) -> None:
        # Arrange
        title = fake_en.task_title()
        dashboard_page.open(dashboard_page.URL)
        dashboard_page.open_create_task()
        dashboard_page.task_form.fill_form(
            title=title,
            description=fake_en.task_description(),
            due_date=fake_en.task_due_date(),
        )

        # Act
        with dashboard_page.page.expect_response(
            lambda response: (
                response.request.method == "POST"
                and response.url.endswith(APIRoute.TASKS)
            )
        ) as response_info:
            dashboard_page.task_form.click_save()

        # Assert
        response = response_info.value
        assert response.status == HTTPStatus.CREATED
        task_id = UUID(response.json()["id"])
        task_ids_to_cleanup.append(task_id)
        task_card = dashboard_page.task_card(str(task_id))
        dashboard_page.task_form.check_closed_form()
        task_card.check_title(title)
        dashboard_page.reload()
        task_card.check_title(title)

    @allure.story(Story.TASKS_EDIT)
    @allure.title("Изменение задачи через UI")
    @allure.severity(allure.severity_level.CRITICAL)
    def test_edit_task(
        self,
        dashboard_page: TasksDashboardPage,
        created_task: TaskFixture,
    ) -> None:
        # Arrange
        dashboard_page.open(dashboard_page.URL)

        task_card = dashboard_page.task_card(str(created_task.task_id))
        task_card.check_title(created_task.request.title)
        title = fake_en.task_title()
        description = fake_en.task_description()
        status = "done" if created_task.request.status != "done" else "todo"
        due_date = fake_en.task_due_date()

        # Act
        task_card.click_edit_button()
        dashboard_page.task_form.fill_form(
            title=title, description=description, status=status, due_date=due_date
        )
        dashboard_page.task_form.click_save()

        # Assert
        dashboard_page.task_form.check_closed_form()
        dashboard_page.reload()
        task_card.check_title(title)
        task_card.check_status("Completed" if status == "done" else "To do")
        task_card.check_description(description)
        task_card.check_due_date(due_date)

    @allure.story(Story.TASKS_DELETE)
    @allure.title("Удаление задачи через UI")
    @allure.severity(allure.severity_level.CRITICAL)
    def test_delete_task(
        self, dashboard_page: TasksDashboardPage, created_task: TaskFixture
    ) -> None:
        # Arrange
        dashboard_page.open(dashboard_page.URL)
        task_card = dashboard_page.task_card(str(created_task.task_id))
        task_card.check_title(created_task.request.title)

        # Act
        task_card.click_delete_button()
        dashboard_page.confirm_delete_task()
        expect(dashboard_page.delete_task_modal).to_be_hidden()
        dashboard_page.reload()

        # Assert
        dashboard_page.check_empty_state()
        expect(task_card.card).to_have_count(0)
