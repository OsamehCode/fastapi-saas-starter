"""Authentication business logic, independent of the HTTP layer.

Keeping register/login here (standard library only) means the rules are
unit-testable without FastAPI and reusable from a CLI or worker later.
The API layer translates these exceptions into HTTP status codes.
"""

from __future__ import annotations

from dataclasses import dataclass

from .config import Settings
from .db import DuplicateEmailError, User, UserRepository
from .security import TokenError, create_token, hash_password, verify_password, verify_token


class RegistrationError(ValueError):
    """Raised when registration input is invalid or the email is taken."""


class InvalidCredentialsError(ValueError):
    """Raised when login fails. Deliberately vague: no user enumeration."""


@dataclass(frozen=True)
class AuthResult:
    """A successfully authenticated user plus a fresh access token."""

    user: User
    access_token: str
    token_type: str = "bearer"
    expires_in: int = 3600


class AuthService:
    """Register, log in, and resolve tokens to users."""

    def __init__(self, repository: UserRepository, settings: Settings) -> None:
        self._repository = repository
        self._settings = settings

    def _issue(self, user: User) -> AuthResult:
        token = create_token(
            str(user.id),
            self._settings.secret_key,
            ttl_seconds=self._settings.token_ttl_seconds,
            extra_claims={"email": user.email},
        )
        return AuthResult(
            user=user,
            access_token=token,
            expires_in=self._settings.token_ttl_seconds,
        )

    def register(self, email: str, password: str, display_name: str = "") -> AuthResult:
        """Create an account and return it with a token.

        Raises :class:`RegistrationError` for an invalid/taken email or a
        too-short password.
        """
        try:
            password_hash = hash_password(
                password, iterations=self._settings.pbkdf2_iterations
            )
            user = self._repository.create_user(email, display_name, password_hash)
        except DuplicateEmailError as exc:
            raise RegistrationError("email already registered") from exc
        except ValueError as exc:
            raise RegistrationError(str(exc)) from exc
        return self._issue(user)

    def login(self, email: str, password: str) -> AuthResult:
        """Verify credentials and return the user with a fresh token.

        Unknown email and wrong password raise the same
        :class:`InvalidCredentialsError` with the same message.
        """
        user = self._repository.get_by_email(email)
        if user is None or not verify_password(password, user.password_hash):
            raise InvalidCredentialsError("invalid email or password")
        return self._issue(user)

    def user_from_token(self, token: str) -> User:
        """Resolve a bearer token to its user.

        Raises :class:`TokenError` for an invalid/expired token, or when
        the token's user no longer exists (e.g. after account deletion).
        """
        payload = verify_token(token, self._settings.secret_key)
        try:
            user_id = int(str(payload["sub"]))
        except (KeyError, ValueError) as exc:
            raise TokenError("token subject is not a user id") from exc
        user = self._repository.get_by_id(user_id)
        if user is None:
            raise TokenError("token user no longer exists")
        return user
