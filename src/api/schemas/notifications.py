from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel


class EventType(StrEnum):
    USER_REGISTERED = "user.registered"
    TASK_CREATED = "task.created"
    TASK_UPDATED = "task.updated"
    TASK_COMPLETED = "task.completed"
    TASK_DELETED = "task.deleted"


class BaseNotificationSchema(BaseModel):
    id: UUID
    event_id: UUID
    user_id: UUID
    event_type: EventType
    task_id: UUID | None
    title: str
    message: str
    is_read: bool
    created_at: datetime
    read_at: datetime | None


class GetNotificationResponseSchema(BaseNotificationSchema):
    pass


class GetNotificationsListResponseSchema(BaseModel):
    items: list[BaseNotificationSchema]
    total: int
    page: int
    page_size: int


class GetUnreadNotificationsCountResponseSchema(BaseModel):
    count: int


class MarkReadNotificationResponseSchema(BaseNotificationSchema):
    pass


class MarkUnreadNotificationResponseSchema(BaseNotificationSchema):
    pass
