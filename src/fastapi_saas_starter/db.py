"""SQLite persistence via the standard-library :mod:`sqlite3`.

A thin repository layer: SQL lives here and nowhere else, so swapping
SQLite for PostgreSQL (or an ORM) later means rewriting this one module.
No FastAPI (or any third-party) import is needed to use it.
"""

from __future__ import annotations

import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timezone


class DuplicateEmailError(ValueError):
    """Raised when creating/updating a user with an email already in use."""


class UserNotFoundError(LookupError):
    """Raised when an operation targets a user id that does not exist."""


@dataclass(frozen=True)
class User:
    """A user row. ``password_hash`` must never be serialized to clients."""

    id: int
    email: str
    display_name: str
    password_hash: str
    created_at: str

    def public_dict(self) -> dict[str, object]:
        """Return the client-safe view of this user (no password hash)."""
        return {
            "id": self.id,
            "email": self.email,
            "display_name": self.display_name,
            "created_at": self.created_at,
        }


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def normalize_email(email: str) -> str:
    """Normalize an email for storage/lookup (trim + lowercase)."""
    normalized = email.strip().lower()
    if "@" not in normalized or normalized.startswith("@") or normalized.endswith("@"):
        raise ValueError(f"invalid email address: {email!r}")
    return normalized


class UserRepository:
    """CRUD operations for the ``users`` table.

    ``database_path`` may be a file path or ``":memory:"`` (tests). A lock
    serializes access so one repository can be shared across FastAPI's
    thread pool; SQLite itself remains the source of truth on disk.
    """

    def __init__(self, database_path: str = ":memory:") -> None:
        self._connection = sqlite3.connect(database_path, check_same_thread=False)
        self._connection.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        self.initialize()

    def initialize(self) -> None:
        """Create the schema if it does not exist (idempotent)."""
        with self._lock, self._connection:
            self._connection.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id            INTEGER PRIMARY KEY AUTOINCREMENT,
                    email         TEXT NOT NULL UNIQUE,
                    display_name  TEXT NOT NULL DEFAULT '',
                    password_hash TEXT NOT NULL,
                    created_at    TEXT NOT NULL
                )
                """
            )

    def close(self) -> None:
        """Close the underlying connection."""
        with self._lock:
            self._connection.close()

    # -- create -----------------------------------------------------------

    def create_user(self, email: str, display_name: str, password_hash: str) -> User:
        """Insert a user; raises :class:`DuplicateEmailError` on conflict."""
        normalized = normalize_email(email)
        try:
            with self._lock, self._connection:
                cursor = self._connection.execute(
                    "INSERT INTO users (email, display_name, password_hash, created_at)"
                    " VALUES (?, ?, ?, ?)",
                    (normalized, display_name.strip(), password_hash, _utc_now_iso()),
                )
                user_id = int(cursor.lastrowid)
        except sqlite3.IntegrityError as exc:
            raise DuplicateEmailError(
                f"email already registered: {normalized}"
            ) from exc
        user = self.get_by_id(user_id)
        assert user is not None  # just inserted
        return user

    # -- read -------------------------------------------------------------

    @staticmethod
    def _to_user(row: sqlite3.Row) -> User:
        return User(
            id=int(row["id"]),
            email=str(row["email"]),
            display_name=str(row["display_name"]),
            password_hash=str(row["password_hash"]),
            created_at=str(row["created_at"]),
        )

    def get_by_id(self, user_id: int) -> User | None:
        """Return the user with ``user_id``, or ``None``."""
        with self._lock:
            row = self._connection.execute(
                "SELECT * FROM users WHERE id = ?", (user_id,)
            ).fetchone()
        return self._to_user(row) if row is not None else None

    def get_by_email(self, email: str) -> User | None:
        """Return the user with ``email`` (normalized), or ``None``."""
        try:
            normalized = normalize_email(email)
        except ValueError:
            return None
        with self._lock:
            row = self._connection.execute(
                "SELECT * FROM users WHERE email = ?", (normalized,)
            ).fetchone()
        return self._to_user(row) if row is not None else None

    def list_users(self, *, limit: int = 100, offset: int = 0) -> list[User]:
        """Return users ordered by id, paginated by ``limit``/``offset``."""
        if limit <= 0 or offset < 0:
            raise ValueError("limit must be positive and offset non-negative")
        with self._lock:
            rows = self._connection.execute(
                "SELECT * FROM users ORDER BY id LIMIT ? OFFSET ?", (limit, offset)
            ).fetchall()
        return [self._to_user(row) for row in rows]

    def count_users(self) -> int:
        """Return the total number of users."""
        with self._lock:
            row = self._connection.execute("SELECT COUNT(*) FROM users").fetchone()
        return int(row[0])

    # -- update / delete ----------------------------------------------------

    def update_user(
        self,
        user_id: int,
        *,
        display_name: str | None = None,
        email: str | None = None,
    ) -> User:
        """Update mutable profile fields; returns the updated user.

        Raises :class:`UserNotFoundError` for an unknown id and
        :class:`DuplicateEmailError` if the new email is taken.
        """
        current = self.get_by_id(user_id)
        if current is None:
            raise UserNotFoundError(f"no user with id {user_id}")
        new_name = current.display_name if display_name is None else display_name.strip()
        new_email = current.email if email is None else normalize_email(email)
        try:
            with self._lock, self._connection:
                self._connection.execute(
                    "UPDATE users SET display_name = ?, email = ? WHERE id = ?",
                    (new_name, new_email, user_id),
                )
        except sqlite3.IntegrityError as exc:
            raise DuplicateEmailError(f"email already registered: {new_email}") from exc
        updated = self.get_by_id(user_id)
        assert updated is not None
        return updated

    def delete_user(self, user_id: int) -> bool:
        """Delete a user; return True if a row was removed."""
        with self._lock, self._connection:
            cursor = self._connection.execute(
                "DELETE FROM users WHERE id = ?", (user_id,)
            )
            return cursor.rowcount > 0
