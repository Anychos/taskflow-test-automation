from uuid import UUID

from httpx import Client

from src.api.config import settings
from tools.allure_http import attach_request, attach_response


def notification_client_builder(user_id: UUID) -> Client:
    return Client(
        base_url=settings.notification_client.url,
        timeout=settings.http_client.timeout,
        headers={
            "X-Service-Token": settings.notification_client.api_key,
            "X-User-ID": str(user_id),
        },
        event_hooks={"request": [attach_request], "response": [attach_response]},
    )
