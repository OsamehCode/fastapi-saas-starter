"""Repository-layer tests against in-memory SQLite."""

import pytest

from fastapi_saas_starter.db import DuplicateEmailError, UserNotFoundError, UserRepository


def test_create_and_fetch_user(repository: UserRepository) -> None:
    user = repository.create_user("Ada@Example.com ", "Ada", "hash-1")
    assert user.id >= 1
    assert user.email == "ada@example.com"  # normalized
    assert repository.get_by_id(user.id) == user
    assert repository.get_by_email("ADA@example.com") == user
    assert repository.count_users() == 1
    assert "password_hash" not in user.public_dict()


def test_duplicate_email_rejected(repository: UserRepository) -> None:
    repository.create_user("ada@example.com", "Ada", "hash-1")
    with pytest.raises(DuplicateEmailError):
        repository.create_user("ada@example.com", "Other Ada", "hash-2")


def test_invalid_email_rejected(repository: UserRepository) -> None:
    with pytest.raises(ValueError, match="invalid email"):
        repository.create_user("not-an-email", "Nobody", "hash")


def test_update_and_delete_user(repository: UserRepository) -> None:
    user = repository.create_user("ada@example.com", "Ada", "hash-1")
    updated = repository.update_user(user.id, display_name="Ada Lovelace")
    assert updated.display_name == "Ada Lovelace"
    assert updated.email == "ada@example.com"

    renamed = repository.update_user(user.id, email="countess@example.com")
    assert renamed.email == "countess@example.com"
    assert repository.get_by_email("ada@example.com") is None

    assert repository.delete_user(user.id)
    assert repository.get_by_id(user.id) is None
    assert not repository.delete_user(user.id)  # already gone


def test_update_unknown_user_and_email_conflict(repository: UserRepository) -> None:
    repository.create_user("ada@example.com", "Ada", "hash-1")
    other = repository.create_user("grace@example.com", "Grace", "hash-2")
    with pytest.raises(DuplicateEmailError):
        repository.update_user(other.id, email="ada@example.com")
    with pytest.raises(UserNotFoundError):
        repository.update_user(999_999, display_name="Ghost")


def test_list_users_pagination(repository: UserRepository) -> None:
    for i in range(5):
        repository.create_user(f"user{i}@example.com", f"User {i}", "hash")
    page = repository.list_users(limit=2, offset=2)
    assert [u.email for u in page] == ["user2@example.com", "user3@example.com"]
    assert repository.count_users() == 5
