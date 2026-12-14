from uuid import UUID

from src.api.assertions.base import assert_field_value
from src.api.schemas.notifications import EventType, GetNotificationResponseSchema


def assert_get_notification_response(
    notification_id: UUID,
    user_id: UUID,
    event_type: EventType,
    task_id: UUID | None,
    title: str,
    message: str,
    is_read: bool,
    get_notification_response: GetNotificationResponseSchema,
    event_id: UUID | None = None,
) -> None:
    assert_field_value(notification_id, get_notification_response.id, "id")
    if event_id is not None:
        assert_field_value(event_id, get_notification_response.event_id, "event_id")
    assert_field_value(user_id, get_notification_response.user_id, "user_id")
    assert_field_value(event_type, get_notification_response.event_type, "event_type")
    assert_field_value(task_id, get_notification_response.task_id, "task_id")
    assert_field_value(title, get_notification_response.title, "title")
    assert_field_value(message, get_notification_response.message, "message")
    assert_field_value(is_read, get_notification_response.is_read, "is_read")
