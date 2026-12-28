"""Shared fixtures. Core tests need no third-party packages."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

# Allow running pytest from a fresh checkout without installing first.
SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from fastapi_saas_starter.config import Settings  # noqa: E402
from fastapi_saas_starter.db import UserRepository  # noqa: E402
from fastapi_saas_starter.services import AuthService  # noqa: E402


@pytest.fixture()
def settings() -> Settings:
    # Low iteration count keeps the suite fast; production default is 260k.
    return Settings(
        database_path=":memory:",
        secret_key="test-secret-not-for-production",
        token_ttl_seconds=3600,
        pbkdf2_iterations=1_000,
    )


@pytest.fixture()
def repository() -> UserRepository:
    repo = UserRepository(":memory:")
    yield repo
    repo.close()


@pytest.fixture()
def auth(repository: UserRepository, settings: Settings) -> AuthService:
    return AuthService(repository, settings)
