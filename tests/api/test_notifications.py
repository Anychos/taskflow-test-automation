from http import HTTPStatus
from time import sleep
from uuid import UUID

import pytest

from src.api.assertions.base import assert_status_code
from src.api.assertions.notifications import assert_get_notification_response
from src.api.clients.notification import NotificationAPIClient
from src.api.fixtures.auth import UserFixture
from src.api.fixtures.tasks import TaskFixture
from src.api.schemas.notifications import (
    BaseNotificationSchema,
    EventType,
    GetNotificationResponseSchema,
    GetNotificationsListResponseSchema,
)


@pytest.mark.api
@pytest.mark.notifications
class TestNotifications:
    def _wait_for_task_created_notification(
        self, notifications_client: NotificationAPIClient, task_id: UUID
    ) -> BaseNotificationSchema:
        """Функция возвращает данные созданного уведомления по новой задаче"""
        for _ in range(10):
            response = notifications_client.get_notifications_list_api()
            assert_status_code(expected=HTTPStatus.OK, actual=response.status_code)
            notifications = GetNotificationsListResponseSchema.model_validate_json(
                response.content
            )
            for notification in notifications.items:
                if (
                    notification.task_id == task_id
                    and notification.event_type == EventType.TASK_CREATED
                ):
                    return notification
            sleep(1)

        pytest.fail(
            f"Уведомление task.created для задачи {task_id} не найдено за 10 попыток"
        )

    @pytest.mark.e2e
    def test_get_notification_returns_200(
        self,
        registered_user: UserFixture,
        created_task: TaskFixture,
        notifications_client: NotificationAPIClient,
    ) -> None:
        # Arrange
        notification = self._wait_for_task_created_notification(
            notifications_client, created_task.task_id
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
