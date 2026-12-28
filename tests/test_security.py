"""Password hashing and token tests (standard library only)."""

import pytest

from fastapi_saas_starter.security import (
    TokenError,
    create_token,
    hash_password,
    verify_password,
    verify_token,
)

SECRET = "test-secret-not-for-production"


def test_password_hash_round_trip() -> None:
    stored = hash_password("correct horse battery", iterations=1_000)
    assert stored.startswith("pbkdf2_sha256$1000$")
    assert "correct horse" not in stored
    assert verify_password("correct horse battery", stored)
    assert not verify_password("wrong password", stored)


def test_password_hashes_use_random_salt() -> None:
    first = hash_password("same-password-123", iterations=1_000)
    second = hash_password("same-password-123", iterations=1_000)
    assert first != second
    assert verify_password("same-password-123", first)
    assert verify_password("same-password-123", second)


def test_short_password_rejected() -> None:
    with pytest.raises(ValueError, match="at least 8"):
        hash_password("short", iterations=1_000)


def test_verify_password_malformed_stored_value() -> None:
    assert not verify_password("whatever-123", "not-a-hash")
    assert not verify_password("whatever-123", "bcrypt$1000$AAAA$BBBB")
    assert not verify_password("whatever-123", "pbkdf2_sha256$NaN$!!$??")


def test_token_sign_and_verify() -> None:
    token = create_token("42", SECRET, ttl_seconds=600, now=1_000_000,
                         extra_claims={"email": "ada@example.com"})
    payload = verify_token(token, SECRET, now=1_000_100)
    assert payload["sub"] == "42"
    assert payload["email"] == "ada@example.com"
    assert payload["iat"] == 1_000_000
    assert payload["exp"] == 1_000_600


def test_token_extra_claims_cannot_override_reserved() -> None:
    token = create_token("1", SECRET, ttl_seconds=60, now=100,
                         extra_claims={"sub": "999", "exp": 999_999_999})
    payload = verify_token(token, SECRET, now=110)
    assert payload["sub"] == "1"
    assert payload["exp"] == 160


def test_token_expired() -> None:
    token = create_token("42", SECRET, ttl_seconds=60, now=1_000)
    with pytest.raises(TokenError, match="expired"):
        verify_token(token, SECRET, now=1_060)


def test_token_wrong_secret_rejected() -> None:
    token = create_token("42", SECRET, now=1_000)
    with pytest.raises(TokenError, match="signature"):
        verify_token(token, "a-different-secret", now=1_001)


def test_token_tampered_payload_rejected() -> None:
    token = create_token("42", SECRET, now=1_000)
    header, _payload, signature = token.split(".")
    forged_payload = create_token("1", SECRET, now=1_000).split(".")[1]
    forged = f"{header}.{forged_payload}.{signature}"
    with pytest.raises(TokenError, match="signature"):
        verify_token(forged, SECRET, now=1_001)


def test_token_malformed_rejected() -> None:
    for bad in ["", "only-one-segment", "a.b", "a.b.c.d", "!.!.!"]:
        with pytest.raises(TokenError):
            verify_token(bad, SECRET)
