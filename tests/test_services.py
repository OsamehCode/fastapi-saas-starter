"""Auth service and config tests (no FastAPI required)."""

import pytest

from fastapi_saas_starter.config import DEV_ONLY_SECRET, Settings
from fastapi_saas_starter.security import TokenError
from fastapi_saas_starter.services import (
    AuthService,
    InvalidCredentialsError,
    RegistrationError,
)


def test_register_then_login(auth: AuthService) -> None:
    registered = auth.register("ada@example.com", "correct horse battery", "Ada")
    assert registered.user.email == "ada@example.com"
    assert registered.access_token
    assert registered.token_type == "bearer"

    logged_in = auth.login("ada@example.com", "correct horse battery")
    assert logged_in.user.id == registered.user.id
    assert auth.user_from_token(logged_in.access_token).id == registered.user.id


def test_register_duplicate_email(auth: AuthService) -> None:
    auth.register("ada@example.com", "correct horse battery")
    with pytest.raises(RegistrationError, match="already registered"):
        auth.register("ada@example.com", "another-password-1")


def test_register_short_password(auth: AuthService) -> None:
    with pytest.raises(RegistrationError, match="at least 8"):
        auth.register("ada@example.com", "short")


def test_login_failures_are_indistinguishable(auth: AuthService) -> None:
    auth.register("ada@example.com", "correct horse battery")
    with pytest.raises(InvalidCredentialsError, match="invalid email or password"):
        auth.login("ada@example.com", "wrong-password-1")
    with pytest.raises(InvalidCredentialsError, match="invalid email or password"):
        auth.login("nobody@example.com", "correct horse battery")


def test_token_for_deleted_user_rejected(auth: AuthService) -> None:
    result = auth.register("ada@example.com", "correct horse battery")
    auth._repository.delete_user(result.user.id)  # noqa: SLF001 - test setup
    with pytest.raises(TokenError, match="no longer exists"):
        auth.user_from_token(result.access_token)


def test_settings_from_env() -> None:
    settings = Settings.from_env(
        {
            "APP_NAME": "my-saas",
            "DATABASE_PATH": "/tmp/my.db",
            "SECRET_KEY": "a-long-random-secret",
            "TOKEN_TTL_SECONDS": "7200",
            "PBKDF2_ITERATIONS": "5000",
        }
    )
    assert settings.app_name == "my-saas"
    assert settings.database_path == "/tmp/my.db"
    assert settings.token_ttl_seconds == 7200
    assert settings.pbkdf2_iterations == 5000
    assert not settings.using_dev_secret


def test_settings_defaults_use_dev_secret() -> None:
    settings = Settings.from_env({})
    assert settings.secret_key == DEV_ONLY_SECRET
    assert settings.using_dev_secret


def test_settings_reject_bad_numbers() -> None:
    with pytest.raises(ValueError, match="TOKEN_TTL_SECONDS"):
        Settings.from_env({"TOKEN_TTL_SECONDS": "soon"})
    with pytest.raises(ValueError, match="must be positive"):
        Settings.from_env({"PBKDF2_ITERATIONS": "0"})
