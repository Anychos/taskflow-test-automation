from enum import StrEnum


class APIRoute(StrEnum):
    REGISTER = "/api/v1/auth/register"
    LOGIN = "/api/v1/auth/login"
    GET_USER_ME = "/api/v1/auth/me"
    GET_CSRF = "/api/v1/auth/csrf"
    LOGOUT = "/api/v1/auth/logout"

    TASKS = "/api/v1/tasks"

    NOTIFICATIONS = "/api/v1/notifications"

    HEALTH = "/health"


class UIRoute(StrEnum):
    REGISTER = "/register"
    LOGIN = "/login"
    DASHBOARD = "/tasks"
