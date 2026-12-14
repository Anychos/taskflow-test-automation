from http import HTTPStatus

import allure
import pytest
from pydantic import SecretStr

from src.api.assertions.auth import (
    assert_get_user_me_response,
    assert_login_response,
    assert_register_response,
)
from src.api.assertions.base import (
    assert_http_error_response,
    assert_status_code,
    assert_validation_error_response,
)
from src.api.clients.auth import AuthAPIClient
from src.api.fixtures.auth import UserFixture
from src.api.schemas.auth import (
    LoginRequestSchema,
    LoginResponseSchema,
    RegisterRequestSchema,
    RegisterResponseSchema,
    UserResponseSchema,
)
from src.api.schemas.errors import BaseErrorSchema, ErrorDetailSchema, HttpErrorSchema
from tools.allure import Epic, Feature, Story
from tools.data_generator import fake_en


@pytest.mark.api
@pytest.mark.auth
@pytest.mark.regression
@allure.epic(Epic.API)
@allure.feature(Feature.AUTHORIZATION)
class TestAuth:
    @pytest.mark.smoke
    @allure.story(Story.REGISTRATION)
    @allure.title("Регистрация пользователя")
    @allure.severity(allure.severity_level.CRITICAL)
    def test_registration_new_user_returns_201(
        self, auth_client: AuthAPIClient
    ) -> None:
        # Arrange
        register_request = RegisterRequestSchema()

        # Act
        register_response = auth_client.register_api(body=register_request)

        # Assert
        assert_status_code(
            expected=HTTPStatus.CREATED, actual=register_response.status_code
        )
        response_data = RegisterResponseSchema.model_validate_json(
            register_response.content
        )
        assert_register_response(register_request, response_data)

    @pytest.mark.smoke
    @allure.story(Story.LOGIN)
    @allure.title("Логин пользователя")
    @allure.severity(allure.severity_level.CRITICAL)
    def test_login_existing_user_returns_200(
        self, auth_client: AuthAPIClient, registered_user: UserFixture
    ) -> None:
        # Arrange
        login_request = registered_user.login_data

        # Act
        login_response = auth_client.login_api(body=login_request)

        # Assert
        assert_status_code(expected=HTTPStatus.OK, actual=login_response.status_code)
        response_data = LoginResponseSchema.model_validate_json(login_response.content)
        assert_login_response(login_request, response_data, registered_user.user_id)

        me_response = auth_client.get_user_me_api()
        assert_status_code(expected=HTTPStatus.OK, actual=me_response.status_code)
        current_user = UserResponseSchema.model_validate_json(me_response.content)
        assert_get_user_me_response(response_data, current_user)

    @pytest.mark.parametrize(
        "email, password, expected_details",
        [
            pytest.param(
                "",
                SecretStr("Validpass123!"),
                [
                    ErrorDetailSchema(
                        loc=["body", "email"],
                        msg="Value error, Invalid email format",
                        type="value_error",
                    )
                ],
                id="empty-email",
            ),
            pytest.param(
                "invalid-email",
                SecretStr("Validpass123!"),
                [
                    ErrorDetailSchema(
                        loc=["body", "email"],
                        msg="Value error, Invalid email format",
                        type="value_error",
                    )
                ],
                id="invalid-email",
            ),
            pytest.param(
                "check@example.com",
                SecretStr(""),
                [
                    ErrorDetailSchema(
                        loc=["body", "password"],
                        msg="String should have at least 8 characters",
                        type="string_too_short",
                    )
                ],
                id="empty-password",
            ),
            pytest.param(
                "check@example.com",
                SecretStr("a" * 7),
                [
                    ErrorDetailSchema(
                        loc=["body", "password"],
                        msg="String should have at least 8 characters",
                        type="string_too_short",
                    )
                ],
                id="password-min-minus-one",
            ),
            pytest.param(
                "check@example.com",
                SecretStr("a" * 65),
                [
                    ErrorDetailSchema(
                        loc=["body", "password"],
                        msg="String should have at most 64 characters",
                        type="string_too_long",
                    )
                ],
                id="password-max-plus-one",
            ),
        ],
    )
    @allure.story(Story.REGISTRATION)
    @allure.title("Регистрация пользователя с некорректными данными {param_id}")
    @allure.severity(allure.severity_level.NORMAL)
    def test_registration_incorrect_data_returns_422(
        self,
        auth_client: AuthAPIClient,
        email: str,
        password: SecretStr,
        expected_details: list[ErrorDetailSchema],
    ) -> None:
        # Arrange
        register_request = RegisterRequestSchema.model_construct(
            email=email,
            password=password.get_secret_value(),
        )

        # Act
        register_response = auth_client.register_api(body=register_request)

        # Assert
        assert_status_code(
            expected=HTTPStatus.UNPROCESSABLE_ENTITY,
            actual=register_response.status_code,
        )
        response_data = HttpErrorSchema.model_validate_json(register_response.content)
        assert_validation_error_response(
            actual_response=response_data, expected_details=expected_details
        )

    @allure.story(Story.REGISTRATION)
    @allure.title("Регистрация пользователя с зарегистрированным email")
    @allure.severity(allure.severity_level.NORMAL)
    def test_registration_with_existing_email_returns_409(
        self, auth_client: AuthAPIClient, registered_user: UserFixture
    ) -> None:
        # Arrange
        expected_error = HttpErrorSchema(
            error=BaseErrorSchema(
                code="EMAIL_EXISTS",
                message="Email is already registered",
                details=[],
            )
        )
        register_request = RegisterRequestSchema(
            email=registered_user.email, password=registered_user.password
        )

        # Act
        register_response = auth_client.register_api(body=register_request)

        # Assert
        assert_status_code(
            expected=HTTPStatus.CONFLICT, actual=register_response.status_code
        )
        response_data = HttpErrorSchema.model_validate_json(register_response.content)
        assert_http_error_response(
            actual_response=response_data, expected_response=expected_error
        )

    @allure.story(Story.LOGIN)
    @allure.title("Логин несуществующего пользователя")
    @allure.severity(allure.severity_level.NORMAL)
    def test_login_nonexistent_user_returns_401(
        self, auth_client: AuthAPIClient
    ) -> None:
        # Arrange
        expected_error = HttpErrorSchema(
            error=BaseErrorSchema(
                code="INVALID_CREDENTIALS",
                message="Invalid email or password",
                details=[],
            )
        )
        login_request = LoginRequestSchema(
            email=fake_en.email(), password=fake_en.password()
        )

        # Act
        login_response = auth_client.login_api(body=login_request)

        # Assert
        assert_status_code(
            expected=HTTPStatus.UNAUTHORIZED, actual=login_response.status_code
        )
        response_data = HttpErrorSchema.model_validate_json(login_response.content)
        assert_http_error_response(
            actual_response=response_data, expected_response=expected_error
        )

    @allure.story(Story.LOGIN)
    @allure.title("Логин пользователя с некорректным паролем")
    @allure.severity(allure.severity_level.NORMAL)
    def test_login_existing_user_incorrect_password_returns_401(
        self, auth_client: AuthAPIClient, registered_user: UserFixture
    ) -> None:
        # Arrange
        expected_error = HttpErrorSchema(
            error=BaseErrorSchema(
                code="INVALID_CREDENTIALS",
                message="Invalid email or password",
                details=[],
            )
        )
        password = registered_user.password
        first_character = "?" if password.startswith("!") else "!"
        login_request = LoginRequestSchema(
            email=registered_user.email, password=first_character + password[1:]
        )

        # Act
        login_response = auth_client.login_api(body=login_request)

        # Assert
        assert_status_code(
            expected=HTTPStatus.UNAUTHORIZED, actual=login_response.status_code
        )
        response_data = HttpErrorSchema.model_validate_json(login_response.content)
        assert_http_error_response(
            actual_response=response_data, expected_response=expected_error
        )
