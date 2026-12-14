from http import HTTPStatus
from time import sleep
from typing import Literal
from uuid import UUID

import allure
import pytest

from src.api.assertions.base import assert_status_code
from src.api.assertions.notifications import assert_get_notification_response
from src.api.clients.notification import NotificationAPIClient
from src.api.clients.tasks import TasksAPIClient
from src.api.fixtures.auth import UserFixture
from src.api.fixtures.tasks import TaskFixture
from src.api.schemas.notifications import (
    BaseNotificationSchema,
    EventType,
    GetNotificationResponseSchema,
    GetNotificationsListResponseSchema,
)
from src.api.schemas.tasks import PatchTaskRequestSchema


@pytest.mark.api
@pytest.mark.notifications
@allure.severity(allure.severity_level.NORMAL)
class TestNotifications:
    def _wait_for_notification(
        self,
        notifications_client: NotificationAPIClient,
        event_type: EventType,
        task_id: UUID | None,
    ) -> BaseNotificationSchema:
        """Дожидается уведомления нужного типа для указанной задачи."""
        for _ in range(10):
            response = notifications_client.get_notifications_list_api()
            assert_status_code(expected=HTTPStatus.OK, actual=response.status_code)
            notifications = GetNotificationsListResponseSchema.model_validate_json(
                response.content
            )
            for notification in notifications.items:
                if (
                    notification.task_id == task_id
                    and notification.event_type == event_type
                ):
                    return notification
            sleep(1)

        pytest.fail(
            f"Уведомление {event_type} с task_id={task_id} не найдено за 10 попыток"
        )

    @pytest.mark.e2e
    def test_get_notification_user_registered_returns_200(
        self,
        registered_user: UserFixture,
        notifications_client: NotificationAPIClient,
    ) -> None:
        # Arrange
        notification = self._wait_for_notification(
            notifications_client, EventType.USER_REGISTERED, task_id=None
        )

        # Act
        response = notifications_client.get_notification_api(id=notification.id)

        # Assert
        assert_status_code(expected=HTTPStatus.OK, actual=response.status_code)
        actual_notification = GetNotificationResponseSchema.model_validate_json(
            response.content
        )
        assert_get_notification_response(
            notification_id=notification.id,
            event_id=notification.event_id,
            user_id=registered_user.user_id,
            event_type=EventType.USER_REGISTERED,
            task_id=None,
            title="Welcome to TaskFlow!",
            message="Your account has been successfully created.",
            is_read=False,
            get_notification_response=actual_notification,
        )

    @pytest.mark.e2e
    def test_get_notification_task_created_returns_200(
        self,
        registered_user: UserFixture,
        created_task: TaskFixture,
        notifications_client: NotificationAPIClient,
    ) -> None:
        # Arrange
        notification = self._wait_for_notification(
            notifications_client, EventType.TASK_CREATED, created_task.task_id
        )

        # Act
        response = notifications_client.get_notification_api(id=notification.id)

        # Assert
        assert_status_code(expected=HTTPStatus.OK, actual=response.status_code)
        actual_notification = GetNotificationResponseSchema.model_validate_json(
            response.content
        )
        assert_get_notification_response(
            notification_id=notification.id,
            event_id=notification.event_id,
            user_id=registered_user.user_id,
            event_type=EventType.TASK_CREATED,
            task_id=created_task.task_id,
            title="New task created",
            message=f'Your task "{created_task.response.title}" has been created successfully.',
            is_read=False,
            get_notification_response=actual_notification,
        )

    @pytest.mark.e2e
    @pytest.mark.parametrize(
        ("new_status", "event_type", "expected_title", "expected_message"),
        [
            pytest.param(
                "todo",
                EventType.TASK_UPDATED,
                "Task updated",
                'Your task "{title}" has been updated.',
                id="back-to-todo",
            ),
            pytest.param(
                "done",
                EventType.TASK_COMPLETED,
                "Task completed",
                'Congratulations! You have completed "{title}".',
                id="complete-task",
            ),
        ],
    )
    def test_get_notification_after_task_status_change_returns_200(
        self,
        registered_user: UserFixture,
        created_task: TaskFixture,
        tasks_client: TasksAPIClient,
        notifications_client: NotificationAPIClient,
        new_status: Literal["todo", "done"],
        event_type: EventType,
        expected_title: str,
        expected_message: str,
    ) -> None:
        # Arrange
        task = created_task.response
        body = PatchTaskRequestSchema(status=new_status)
        patch_response = tasks_client.patch_task_api(task_id=task.id, body=body)
        assert_status_code(expected=HTTPStatus.OK, actual=patch_response.status_code)
        notification = self._wait_for_notification(
            notifications_client, event_type, task.id
        )

        # Act
        response = notifications_client.get_notification_api(id=notification.id)

        # Assert
        assert_status_code(expected=HTTPStatus.OK, actual=response.status_code)
        actual_notification = GetNotificationResponseSchema.model_validate_json(
            response.content
        )
        assert_get_notification_response(
            notification_id=notification.id,
            event_id=notification.event_id,
            user_id=registered_user.user_id,
            event_type=event_type,
            task_id=task.id,
            title=expected_title,
            message=expected_message.format(title=task.title),
            is_read=False,
            get_notification_response=actual_notification,
        )

    @pytest.mark.e2e
    def test_get_notification_task_deleted_returns_200(
        self,
        registered_user: UserFixture,
        created_task: TaskFixture,
        tasks_client: TasksAPIClient,
        notifications_client: NotificationAPIClient,
    ) -> None:
        # Arrange
        task = created_task.response
        delete_response = tasks_client.delete_task_api(task_id=task.id)
        assert_status_code(
            expected=HTTPStatus.NO_CONTENT, actual=delete_response.status_code
        )
        notification = self._wait_for_notification(
            notifications_client, EventType.TASK_DELETED, task.id
        )

        # Act
        response = notifications_client.get_notification_api(id=notification.id)

        # Assert
        assert_status_code(expected=HTTPStatus.OK, actual=response.status_code)
        actual_notification = GetNotificationResponseSchema.model_validate_json(
            response.content
        )
        assert_get_notification_response(
            notification_id=notification.id,
            event_id=notification.event_id,
            user_id=registered_user.user_id,
            event_type=EventType.TASK_DELETED,
            task_id=task.id,
            title="Task deleted",
            message=f'Your task "{task.title}" has been deleted.',
            is_read=False,
            get_notification_response=actual_notification,
        )
