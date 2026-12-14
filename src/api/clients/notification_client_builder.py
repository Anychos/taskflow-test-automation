from httpx import Client

from src.api.config import settings
from src.api.fixtures.auth import UserFixture
from tools.allure_http import attach_request, attach_response


def notification_client_builder(registered_user: UserFixture) -> Client:
    return Client(
        base_url=settings.notification_client.url,
        timeout=settings.http_client.timeout,
        headers={
            "X-Service-Token": settings.notification_client.api_key,
            "X-User-ID": str(registered_user.user_id),
        },
        event_hooks={"request": [attach_request], "response": [attach_response]},
    )
