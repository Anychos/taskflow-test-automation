from collections.abc import Iterator

import pytest

from src.api.clients.notification import NotificationAPIClient, get_notifications_client
from src.api.fixtures.auth import UserFixture


@pytest.fixture
def notifications_client(
    registered_user: UserFixture,
) -> Iterator[NotificationAPIClient]:
    client = get_notifications_client(registered_user.user_id)

    try:
        yield client
    finally:
        client.close()
