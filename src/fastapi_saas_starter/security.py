"""Password hashing and signed tokens, standard library only.

This module is deliberately dependency-free so the starter runs and is
testable without installing anything, and so every step is readable:

* Passwords use ``hashlib.pbkdf2_hmac`` (SHA-256) with a per-password
  random salt from :mod:`secrets`. The stored string is
  ``pbkdf2_sha256$<iterations>$<salt_b64>$<digest_b64>``.
* Tokens are JWT-*style*: ``base64url(header).base64url(payload).
  base64url(signature)`` where the signature is HMAC-SHA256
  (``hmac``/``hashlib``) over the first two segments — the same shape as
  JWT HS256, implemented here in ~40 lines for learning purposes.

.. warning::
    This is a **starter**, not a production security library. It implements
    the well-known constructions above carefully (constant-time comparison
    via :func:`hmac.compare_digest`, expiry checks, algorithm pinning), but
    production systems should use maintained libraries instead — e.g.
    ``pwdlib``/``argon2-cffi`` or ``passlib`` for passwords and ``PyJWT``
    for tokens — plus a long random ``SECRET_KEY`` from the environment,
    HTTPS, rate limiting, and a real revocation/refresh-token strategy.
    Tokens signed with the default development secret are forgeable.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any

_ALGORITHM = "HS256"
_PASSWORD_SCHEME = "pbkdf2_sha256"
_SALT_BYTES = 16
_MIN_PASSWORD_LENGTH = 8


class TokenError(ValueError):
    """Raised when a token is malformed, forged, or expired."""


# ---------------------------------------------------------------------------
# Passwords
# ---------------------------------------------------------------------------


def hash_password(password: str, *, iterations: int = 260_000) -> str:
    """Hash ``password`` with PBKDF2-HMAC-SHA256 and a fresh random salt.

    Returns a self-describing string that :func:`verify_password` can check
    without any extra stored metadata.
    """
    if len(password) < _MIN_PASSWORD_LENGTH:
        raise ValueError(
            f"password must be at least {_MIN_PASSWORD_LENGTH} characters long"
        )
    if iterations <= 0:
        raise ValueError("iterations must be positive")
    salt = secrets.token_bytes(_SALT_BYTES)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return "$".join(
        [
            _PASSWORD_SCHEME,
            str(iterations),
            base64.b64encode(salt).decode("ascii"),
            base64.b64encode(digest).decode("ascii"),
        ]
    )


def verify_password(password: str, stored: str) -> bool:
    """Return True iff ``password`` matches the ``stored`` hash string.

    Malformed stored values return ``False`` rather than raising, so a
    corrupt row behaves like a wrong password instead of a 500 error.
    Comparison is constant-time.
    """
    try:
        scheme, iterations_raw, salt_b64, digest_b64 = stored.split("$", 3)
        if scheme != _PASSWORD_SCHEME:
            return False
        iterations = int(iterations_raw)
        salt = base64.b64decode(salt_b64.encode("ascii"), validate=True)
        expected = base64.b64decode(digest_b64.encode("ascii"), validate=True)
    except (ValueError, TypeError):
        return False
    candidate = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, iterations
    )
    return hmac.compare_digest(candidate, expected)


# ---------------------------------------------------------------------------
# Signed tokens (JWT-style, HS256-like)
# ---------------------------------------------------------------------------


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment.encode("ascii") + padding.encode("ascii"))


def _sign(signing_input: str, secret: str) -> str:
    signature = hmac.new(
        secret.encode("utf-8"), signing_input.encode("ascii"), hashlib.sha256
    ).digest()
    return _b64url_encode(signature)


def create_token(
    subject: str,
    secret: str,
    *,
    ttl_seconds: int = 3600,
    extra_claims: dict[str, Any] | None = None,
    now: int | None = None,
) -> str:
    """Create a signed token for ``subject`` (typically the user id).

    ``iat``/``exp`` are Unix timestamps. ``now`` is injectable for tests.
    Extra claims may not override ``sub``, ``iat``, or ``exp``.
    """
    if not subject:
        raise ValueError("subject must not be empty")
    if not secret:
        raise ValueError("secret must not be empty")
    if ttl_seconds <= 0:
        raise ValueError("ttl_seconds must be positive")
    issued_at = int(time.time()) if now is None else now
    header = {"alg": _ALGORITHM, "typ": "JWT"}
    payload: dict[str, Any] = dict(extra_claims or {})
    payload.update({"sub": subject, "iat": issued_at, "exp": issued_at + ttl_seconds})
    signing_input = ".".join(
        [
            _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8")),
            _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")),
        ]
    )
    return f"{signing_input}.{_sign(signing_input, secret)}"


def verify_token(token: str, secret: str, *, now: int | None = None) -> dict[str, Any]:
    """Verify ``token`` and return its payload claims.

    Raises :class:`TokenError` for a malformed token, an unexpected
    algorithm, a bad signature, or an expired token. The algorithm is
    pinned to HS256 — the header is never trusted to choose verification.
    """
    parts = token.split(".")
    if len(parts) != 3:
        raise TokenError("token must have three segments")
    header_segment, payload_segment, signature_segment = parts
    try:
        header = json.loads(_b64url_decode(header_segment))
        payload = json.loads(_b64url_decode(payload_segment))
    except (ValueError, TypeError) as exc:
        raise TokenError("token segments are not valid base64url JSON") from exc
    if not isinstance(header, dict) or header.get("alg") != _ALGORITHM:
        raise TokenError("unsupported token algorithm")
    if not isinstance(payload, dict) or "sub" not in payload:
        raise TokenError("token payload is missing 'sub'")
    expected_signature = _sign(f"{header_segment}.{payload_segment}", secret)
    if not hmac.compare_digest(expected_signature, signature_segment):
        raise TokenError("token signature is invalid")
    expires_at = payload.get("exp")
    if not isinstance(expires_at, (int, float)):
        raise TokenError("token payload is missing a numeric 'exp'")
    current = int(time.time()) if now is None else now
    if current >= expires_at:
        raise TokenError("token has expired")
    return payload
