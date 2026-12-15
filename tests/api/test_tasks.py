from datetime import date
from http import HTTPStatus
from uuid import UUID

import allure
import pytest

from src.api.assertions.base import (
    assert_http_error_response,
    assert_status_code,
    assert_validation_error_response,
)
from src.api.assertions.tasks import (
    assert_create_task_response,
    assert_get_task_response,
    assert_get_tasks_response,
    assert_patch_task_response,
)
from src.api.clients.tasks import TasksAPIClient
from src.api.fixtures.auth import UserFixture
from src.api.fixtures.tasks import TaskFactory, TaskFixture
from src.api.schemas.errors import BaseErrorSchema, ErrorDetailSchema, HttpErrorSchema
from src.api.schemas.tasks import (
    BaseTaskSchema,
    CreateTaskRequestSchema,
    CreateTaskResponseSchema,
    GetTaskResponseSchema,
    GetTasksQueryParamsSchema,
    GetTasksResponseSchema,
    PaginationSchema,
    PatchTaskRequestSchema,
    PatchTaskResponseSchema,
    TaskStatus,
)
from tools.allure import Epic, Feature, Story


@pytest.mark.api
@pytest.mark.tasks
@pytest.mark.regression
@allure.epic(Epic.API)
@allure.feature(Feature.TASKS)
class TestTasks:
    @pytest.mark.smoke
    @allure.story(Story.TASKS_CREATE)
    @allure.title("Создание задачи")
    @allure.severity(allure.severity_level.CRITICAL)
    def test_create_task_returns_201(
        self,
        tasks_client: TasksAPIClient,
        registered_user: UserFixture,
        task_ids_to_cleanup: list[UUID],
    ) -> None:
        # Arrange
        body = CreateTaskRequestSchema(
            description="Review the test results",
            status="in_progress",
            due_date=date(2030, 6, 20),
        )

        # Act
        response = tasks_client.create_task_api(body=body)

        # Assert
        assert_status_code(expected=HTTPStatus.CREATED, actual=response.status_code)
        task = CreateTaskResponseSchema.model_validate_json(response.content)
        task_ids_to_cleanup.append(task.id)
        assert_create_task_response(body, task, registered_user.user_id)

    @pytest.mark.smoke
    @allure.story(Story.TASKS_GET)
    @allure.title("Получение созданной задачи")
    @allure.severity(allure.severity_level.CRITICAL)
    def test_get_task_returns_created_task(
        self,
        tasks_client: TasksAPIClient,
        created_task: TaskFixture,
    ) -> None:
        # Arrange
        task_id = created_task.task_id

        # Act
        response = tasks_client.get_task_api(task_id=task_id)

        # Assert
        assert_status_code(expected=HTTPStatus.OK, actual=response.status_code)
        task = GetTaskResponseSchema.model_validate_json(response.content)
        assert_get_task_response(created_task.response, task)

    @pytest.mark.smoke
    @allure.story(Story.TASKS_GET)
    @allure.title("Получение списка задач")
    @allure.severity(allure.severity_level.CRITICAL)
    def test_get_tasks_returns_created_task(
        self,
        tasks_client: TasksAPIClient,
        created_task: TaskFixture,
    ) -> None:
        # Arrange
        pagination = PaginationSchema(page=1, limit=10, total=1, pages=1)

        # Act
        response = tasks_client.get_tasks_list_api()

        # Assert
        assert_status_code(expected=HTTPStatus.OK, actual=response.status_code)
        tasks = GetTasksResponseSchema.model_validate_json(response.content)
        assert_get_tasks_response([created_task.response], pagination, tasks)

    @pytest.mark.smoke
    @allure.story(Story.TASKS_EDIT)
    @allure.title("Изменение задачи и проверка сохранения")
    @allure.severity(allure.severity_level.CRITICAL)
    def test_patch_task_returns_updated_task(
        self,
        tasks_client: TasksAPIClient,
        created_task: TaskFixture,
        registered_user: UserFixture,
    ) -> None:
        # Arrange
        assert_create_task_response(
            created_task.request, created_task.response, registered_user.user_id
        )
        body = PatchTaskRequestSchema(
            title="Release checklist completed", status="done"
        )

        # Act
        response = tasks_client.patch_task_api(task_id=created_task.task_id, body=body)

        # Assert
        assert_status_code(expected=HTTPStatus.OK, actual=response.status_code)
        task = PatchTaskResponseSchema.model_validate_json(response.content)
        assert_patch_task_response(body, created_task.response, task)
        saved_response = tasks_client.get_task_api(task_id=created_task.task_id)
        assert_status_code(expected=HTTPStatus.OK, actual=saved_response.status_code)
        saved_task = GetTaskResponseSchema.model_validate_json(saved_response.content)
        assert_patch_task_response(body, created_task.response, saved_task)

    @pytest.mark.parametrize(
        "body",
        [
            pytest.param(PatchTaskRequestSchema(title="New task title"), id="title"),
            pytest.param(PatchTaskRequestSchema(status="done"), id="status"),
            pytest.param(PatchTaskRequestSchema(due_date=None), id="clear-due-date"),
        ],
    )
    @allure.story(Story.TASKS_EDIT)
    @allure.title("Изменение только одного поля задачи")
    @allure.severity(allure.severity_level.NORMAL)
    def test_patch_task_updates_only_requested_field(
        self,
        tasks_client: TasksAPIClient,
        created_task: TaskFixture,
        body: PatchTaskRequestSchema,
    ) -> None:
        # Act
        response = tasks_client.patch_task_api(task_id=created_task.task_id, body=body)

        # Assert
        assert_status_code(expected=HTTPStatus.OK, actual=response.status_code)
        task = PatchTaskResponseSchema.model_validate_json(response.content)
        assert_patch_task_response(body, created_task.response, task)
        saved_response = tasks_client.get_task_api(task_id=created_task.task_id)
        assert_status_code(expected=HTTPStatus.OK, actual=saved_response.status_code)
        saved_task = GetTaskResponseSchema.model_validate_json(saved_response.content)
        assert_patch_task_response(body, created_task.response, saved_task)

    @pytest.mark.smoke
    @allure.story(Story.TASKS_DELETE)
    @allure.title("Удаление задачи")
    @allure.severity(allure.severity_level.CRITICAL)
    def test_delete_task_returns_204(
        self,
        tasks_client: TasksAPIClient,
        created_task: TaskFixture,
    ) -> None:
        # Arrange
        task_id = created_task.task_id

        # Act
        response = tasks_client.delete_task_api(task_id=task_id)

        # Assert
        assert_status_code(expected=HTTPStatus.NO_CONTENT, actual=response.status_code)
        get_response = tasks_client.get_task_api(task_id=created_task.task_id)
        assert_status_code(
            expected=HTTPStatus.NOT_FOUND, actual=get_response.status_code
        )

    @pytest.mark.parametrize("title", ["a" * 3, "a" * 100], ids=["min", "max"])
    @allure.story(Story.TASKS_CREATE)
    @allure.title("Создание задачи с граничной длиной названия: {param_id}")
    @allure.severity(allure.severity_level.NORMAL)
    def test_create_task_title_boundaries(
        self,
        tasks_client: TasksAPIClient,
        registered_user: UserFixture,
        task_ids_to_cleanup: list[UUID],
        title: str,
    ) -> None:
        # Arrange
        body = CreateTaskRequestSchema(title=title)

        # Act
        response = tasks_client.create_task_api(body=body)

        # Assert
        assert_status_code(expected=HTTPStatus.CREATED, actual=response.status_code)
        task = CreateTaskResponseSchema.model_validate_json(response.content)
        task_ids_to_cleanup.append(task.id)
        assert_create_task_response(body, task, registered_user.user_id)

    @pytest.mark.parametrize(
        "title, message, error_type",
        [
            pytest.param(
                "ab",
                "String should have at least 3 characters",
                "string_too_short",
                id="below-min",
            ),
            pytest.param(
                "a" * 101,
                "String should have at most 100 characters",
                "string_too_long",
                id="above-max",
            ),
        ],
    )
    @allure.story(Story.TASKS_CREATE)
    @allure.title("Создание задачи с некорректной длиной названия: {param_id}")
    @allure.severity(allure.severity_level.NORMAL)
    def test_create_task_invalid_title_returns_422(
        self, tasks_client: TasksAPIClient, title: str, message: str, error_type: str
    ) -> None:
        # Arrange
        body = CreateTaskRequestSchema.model_construct(title=title)
        details = [
            ErrorDetailSchema(loc=["body", "title"], msg=message, type=error_type)
        ]

        # Act
        response = tasks_client.create_task_api(body=body)

        # Assert
        assert_status_code(
            expected=HTTPStatus.UNPROCESSABLE_ENTITY, actual=response.status_code
        )
        error = HttpErrorSchema.model_validate_json(response.content)
        assert_validation_error_response(
            actual_response=error, expected_details=details
        )

    @pytest.mark.parametrize("limit", [0, 51], ids=["below-min", "above-max"])
    @allure.story(Story.TASKS_GET)
    @allure.title("Получение списка с некорректным лимитом: {param_id}")
    @allure.severity(allure.severity_level.NORMAL)
    def test_get_tasks_invalid_limit_returns_422(
        self, tasks_client: TasksAPIClient, limit: int
    ) -> None:
        # Arrange
        params = GetTasksQueryParamsSchema.model_construct(limit=limit)

        # Act
        response = tasks_client.get_tasks_list_api(params=params)

        # Assert
        assert_status_code(
            expected=HTTPStatus.UNPROCESSABLE_ENTITY, actual=response.status_code
        )
        error = HttpErrorSchema.model_validate_json(response.content)
        assert error.error.code == "VALIDATION_ERROR"
        assert error.error.message == "Invalid request data"
        assert error.error.details[0].loc == ["query", "limit"]

    @allure.story(Story.TASKS_GET)
    @allure.title("Другой пользователь не может получить или удалить чужую задачу")
    @allure.severity(allure.severity_level.CRITICAL)
    def test_other_user_cannot_list_read_or_delete_task(
        self,
        tasks_client: TasksAPIClient,
        created_task: TaskFixture,
        second_user_tasks_client: TasksAPIClient,
    ) -> None:
        # Arrange
        task_id = created_task.task_id
        expected_error = HttpErrorSchema(
            error=BaseErrorSchema(
                code="TASK_NOT_FOUND", message="Task not found", details=[]
            )
        )

        # Act
        list_response = second_user_tasks_client.get_tasks_list_api()
        get_response = second_user_tasks_client.get_task_api(task_id=task_id)
        delete_response = second_user_tasks_client.delete_task_api(task_id=task_id)
        owner_response = tasks_client.get_task_api(task_id=task_id)

        # Assert
        assert_status_code(expected=HTTPStatus.OK, actual=list_response.status_code)
        task_list = GetTasksResponseSchema.model_validate_json(list_response.content)
        assert task_list.items == []

        assert_status_code(
            expected=HTTPStatus.NOT_FOUND, actual=get_response.status_code
        )
        get_error = HttpErrorSchema.model_validate_json(get_response.content)
        assert_http_error_response(
            actual_response=get_error, expected_response=expected_error
        )

        assert_status_code(
            expected=HTTPStatus.NOT_FOUND, actual=delete_response.status_code
        )
        delete_error = HttpErrorSchema.model_validate_json(delete_response.content)
        assert_http_error_response(
            actual_response=delete_error, expected_response=expected_error
        )

        assert_status_code(expected=HTTPStatus.OK, actual=owner_response.status_code)
        owner_task = GetTaskResponseSchema.model_validate_json(owner_response.content)
        assert_get_task_response(created_task.response, owner_task)

    def test_empty_search_results_returns_empty_list(
        self, tasks_client: TasksAPIClient
    ) -> None:
        search_params = GetTasksQueryParamsSchema(q="empty results")
        expected_response = GetTasksResponseSchema(
            items=[],
            pagination=PaginationSchema(
                page=search_params.page,
                limit=search_params.limit,
                total=0,
                pages=0,
            ),
        )

        response = tasks_client.get_tasks_list_api(params=search_params)

        assert_status_code(expected=HTTPStatus.OK, actual=response.status_code)
        response_data = GetTasksResponseSchema.model_validate_json(response.content)
        assert_get_tasks_response(
            expected_items=expected_response.items,
            expected_pagination=expected_response.pagination,
            actual=response_data,
        )

    @pytest.mark.parametrize(
        "status",
        [
            pytest.param(
                "todo",
                id="to-do",
            ),
            pytest.param(
                "in_progress",
                id="in-progress",
            ),
            pytest.param(
                "done",
                id="done",
            ),
        ],
    )
    def test_filter_tasks_list_by_status_returns_200(
        self,
        status: TaskStatus,
        tasks_client: TasksAPIClient,
        task_factory: TaskFactory,
    ) -> None:
        task = task_factory(status)
        other_status = "in_progress" if status == "todo" else "todo"
        task_factory(other_status)
        search_params = GetTasksQueryParamsSchema(status=status)
        expected_response = GetTasksResponseSchema(
            items=[
                BaseTaskSchema(
                    title=task.title,
                    description=task.description,
                    status=status,
                    due_date=task.due_date,
                    id=task.id,
                    owner_id=task.owner_id,
                    created_at=task.created_at,
                    updated_at=task.updated_at,
                )
            ],
            pagination=PaginationSchema(
                page=search_params.page,
                limit=search_params.limit,
                total=1,
                pages=1,
            ),
        )
        response = tasks_client.get_tasks_list_api(params=search_params)

        assert_status_code(HTTPStatus.OK, response.status_code)
        response_data = GetTasksResponseSchema.model_validate_json(response.content)
        assert_get_tasks_response(
            expected_items=expected_response.items,
            expected_pagination=expected_response.pagination,
            actual=response_data,
        )
