"""FastAPI application factory and HTTP routes.

This is the only module (besides ``main``) that imports FastAPI. All
business rules live in :mod:`fastapi_saas_starter.services`; handlers here
only validate input (Pydantic), call the service/repository, and map
exceptions to status codes.

Endpoints
---------
- ``GET    /health``         liveness + app name/version
- ``POST   /auth/register``  create account -> user + bearer token (201)
- ``POST   /auth/login``     verify credentials -> user + bearer token
- ``GET    /users/me``       current user (Bearer token required)
- ``PATCH  /users/me``       update display name / email
- ``DELETE /users/me``       delete own account (204)
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Response, status
from pydantic import BaseModel, Field

from . import __version__
from .config import Settings
from .db import DuplicateEmailError, User, UserNotFoundError, UserRepository
from .security import TokenError
from .services import AuthResult, AuthService, InvalidCredentialsError, RegistrationError


# ---------------------------------------------------------------------------
# Request / response schemas
# ---------------------------------------------------------------------------


class RegisterRequest(BaseModel):
    """Payload for ``POST /auth/register``."""

    email: str = Field(..., examples=["ada@example.com"])
    password: str = Field(..., min_length=8, examples=["correct horse battery"])
    display_name: str = Field(default="", max_length=120, examples=["Ada"])


class LoginRequest(BaseModel):
    """Payload for ``POST /auth/login``."""

    email: str = Field(..., examples=["ada@example.com"])
    password: str = Field(..., examples=["correct horse battery"])


class UpdateMeRequest(BaseModel):
    """Payload for ``PATCH /users/me``; omitted fields stay unchanged."""

    display_name: str | None = Field(default=None, max_length=120)
    email: str | None = None


class UserResponse(BaseModel):
    """Client-safe user view — never includes the password hash."""

    id: int
    email: str
    display_name: str
    created_at: str

    @classmethod
    def from_user(cls, user: User) -> "UserResponse":
        return cls(**user.public_dict())  # type: ignore[arg-type]


class AuthResponse(BaseModel):
    """User plus a bearer token, returned by register and login."""

    user: UserResponse
    access_token: str
    token_type: str = "bearer"
    expires_in: int

    @classmethod
    def from_result(cls, result: AuthResult) -> "AuthResponse":
        return cls(
            user=UserResponse.from_user(result.user),
            access_token=result.access_token,
            token_type=result.token_type,
            expires_in=result.expires_in,
        )


class HealthResponse(BaseModel):
    """Payload for ``GET /health``."""

    status: str
    app: str
    version: str


# ---------------------------------------------------------------------------
# Application factory
# ---------------------------------------------------------------------------


def create_app(
    settings: Settings | None = None,
    repository: UserRepository | None = None,
) -> FastAPI:
    """Build the FastAPI app.

    Both arguments are injectable for tests (e.g. an in-memory repository
    and a low PBKDF2 iteration count); by default settings come from the
    environment and the database is the configured SQLite file.
    """
    resolved_settings = settings if settings is not None else Settings.from_env()
    resolved_repository = (
        repository
        if repository is not None
        else UserRepository(resolved_settings.database_path)
    )
    auth = AuthService(resolved_repository, resolved_settings)

    app = FastAPI(
        title=resolved_settings.app_name,
        version=__version__,
        description=(
            "SaaS backend starter: register/login, bearer-token auth, "
            "and user CRUD on SQLite. See README security notes before "
            "using beyond local development."
        ),
    )
    # Exposed for tests/inspection without global state.
    app.state.settings = resolved_settings
    app.state.repository = resolved_repository
    app.state.auth_service = auth

    def current_user(
        authorization: Annotated[str | None, Header()] = None,
    ) -> User:
        """Resolve ``Authorization: Bearer <token>`` to the current user."""
        if not authorization or not authorization.lower().startswith("bearer "):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="missing bearer token",
                headers={"WWW-Authenticate": "Bearer"},
            )
        token = authorization[7:].strip()
        try:
            return auth.user_from_token(token)
        except TokenError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=str(exc),
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc

    @app.get("/health", response_model=HealthResponse, tags=["meta"])
    def health() -> HealthResponse:
        return HealthResponse(
            status="ok", app=resolved_settings.app_name, version=__version__
        )

    @app.post(
        "/auth/register",
        response_model=AuthResponse,
        status_code=status.HTTP_201_CREATED,
        tags=["auth"],
    )
    def register(payload: RegisterRequest) -> AuthResponse:
        try:
            result = auth.register(payload.email, payload.password, payload.display_name)
        except RegistrationError as exc:
            code = (
                status.HTTP_409_CONFLICT
                if "already registered" in str(exc)
                else status.HTTP_422_UNPROCESSABLE_ENTITY
            )
            raise HTTPException(status_code=code, detail=str(exc)) from exc
        return AuthResponse.from_result(result)

    @app.post("/auth/login", response_model=AuthResponse, tags=["auth"])
    def login(payload: LoginRequest) -> AuthResponse:
        try:
            result = auth.login(payload.email, payload.password)
        except InvalidCredentialsError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=str(exc),
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc
        return AuthResponse.from_result(result)

    @app.get("/users/me", response_model=UserResponse, tags=["users"])
    def read_me(user: User = Depends(current_user)) -> UserResponse:
        return UserResponse.from_user(user)

    @app.patch("/users/me", response_model=UserResponse, tags=["users"])
    def update_me(payload: UpdateMeRequest, user: User = Depends(current_user)) -> UserResponse:
        try:
            updated = resolved_repository.update_user(
                user.id, display_name=payload.display_name, email=payload.email
            )
        except DuplicateEmailError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail=str(exc)
            ) from exc
        except (UserNotFoundError, ValueError) as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
            ) from exc
        return UserResponse.from_user(updated)

    @app.delete(
        "/users/me", status_code=status.HTTP_204_NO_CONTENT, tags=["users"]
    )
    def delete_me(user: User = Depends(current_user)) -> Response:
        resolved_repository.delete_user(user.id)
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    return app
