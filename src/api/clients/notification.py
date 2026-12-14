from uuid import UUID

from httpx import Response

from src.api.clients.base import BaseAPIClient
from src.api.clients.notification_client_builder import notification_client_builder
from src.api.fixtures.auth import UserFixture
from tools.routes import APIRoute


class NotificationAPIClient(BaseAPIClient):
    def get_notifications_list_api(self) -> Response:
        return self.get(url=APIRoute.NOTIFICATIONS)

    def get_notification_api(self, *, id: UUID) -> Response:
        return self.get(url=f"{APIRoute.NOTIFICATIONS}/{id}")

    def read_all_notifications_api(self) -> Response:
        return self.post(url=f"{APIRoute.NOTIFICATIONS}/read-all")

    def get_unread_notifications_api(self) -> Response:
        return self.get(url=f"{APIRoute.NOTIFICATIONS}/unread-count")

    def delete_notification_api(self, *, id: UUID) -> Response:
        return self.delete(url=f"{APIRoute.NOTIFICATIONS}/{id}")

    def mark_read_notification_api(self, *, id: UUID) -> Response:
        return self.patch(url=f"{APIRoute.NOTIFICATIONS}/{id}/read")

    def mark_unread_notification_api(self, *, id: UUID) -> Response:
        return self.patch(url=f"{APIRoute.NOTIFICATIONS}/{id}/unread")


def get_notifications_client(registered_user: UserFixture) -> NotificationAPIClient:
    return NotificationAPIClient(client=notification_client_builder(registered_user))
