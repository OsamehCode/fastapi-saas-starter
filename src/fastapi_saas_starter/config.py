"""Environment-based configuration (standard library only).

Settings are read from environment variables so the same code runs in
development, CI, and deployment without edits:

===========================  ==============================================
Variable                     Meaning (default)
===========================  ==============================================
``APP_NAME``                 Display name (``"fastapi-saas-starter"``)
``DATABASE_PATH``            SQLite file path (``"app.db"``; ``":memory:"``
                             is allowed, mainly for tests)
``SECRET_KEY``               Token-signing secret. **Must** be set to a
                             long random value outside local development.
``TOKEN_TTL_SECONDS``        Token lifetime in seconds (``3600``)
``PBKDF2_ITERATIONS``        Password hashing work factor (``260000``)
===========================  ==============================================
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping

#: Development-only fallback secret. It is public in this repository, so any
#: token signed with it can be forged by anyone. Set ``SECRET_KEY`` in the
#: environment for every non-local deployment.
DEV_ONLY_SECRET = "dev-only-change-me-in-production"


def _int_from_env(env: Mapping[str, str], name: str, default: int) -> int:
    raw = env.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer, got {raw!r}") from exc
    if value <= 0:
        raise ValueError(f"{name} must be positive, got {value}")
    return value


@dataclass(frozen=True)
class Settings:
    """Runtime settings for the application."""

    app_name: str = "fastapi-saas-starter"
    database_path: str = "app.db"
    secret_key: str = DEV_ONLY_SECRET
    token_ttl_seconds: int = 3600
    pbkdf2_iterations: int = 260_000

    @property
    def using_dev_secret(self) -> bool:
        """Return True when the public development secret is in use."""
        return self.secret_key == DEV_ONLY_SECRET

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Settings":
        """Build settings from ``env`` (defaults to ``os.environ``)."""
        source: Mapping[str, str] = os.environ if env is None else env
        return cls(
            app_name=source.get("APP_NAME", "fastapi-saas-starter"),
            database_path=source.get("DATABASE_PATH", "app.db"),
            secret_key=source.get("SECRET_KEY", DEV_ONLY_SECRET),
            token_ttl_seconds=_int_from_env(source, "TOKEN_TTL_SECONDS", 3600),
            pbkdf2_iterations=_int_from_env(source, "PBKDF2_ITERATIONS", 260_000),
        )
