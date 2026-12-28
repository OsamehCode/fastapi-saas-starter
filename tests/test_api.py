"""HTTP-layer tests. Skipped automatically when FastAPI is not installed.

In CI (and any environment after ``pip install -e ".[dev]"``) these run
against the real app via Starlette's ``TestClient``.
"""

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")  # required by starlette's TestClient

from fastapi.testclient import TestClient  # noqa: E402

from fastapi_saas_starter.api import create_app  # noqa: E402
from fastapi_saas_starter.config import Settings  # noqa: E402
from fastapi_saas_starter.db import UserRepository  # noqa: E402


@pytest.fixture()
def client() -> TestClient:
    settings = Settings(
        database_path=":memory:",
        secret_key="test-secret-not-for-production",
        pbkdf2_iterations=1_000,
    )
    app = create_app(settings=settings, repository=UserRepository(":memory:"))
    return TestClient(app)


def _register(client: TestClient) -> dict:
    response = client.post(
        "/auth/register",
        json={
            "email": "ada@example.com",
            "password": "correct horse battery",
            "display_name": "Ada",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_health(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["app"] == "fastapi-saas-starter"


def test_register_login_and_me_flow(client: TestClient) -> None:
    registered = _register(client)
    assert registered["user"]["email"] == "ada@example.com"
    assert "password_hash" not in registered["user"]
    token = registered["access_token"]

    me = client.get("/users/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["display_name"] == "Ada"

    login = client.post(
        "/auth/login",
        json={"email": "ada@example.com", "password": "correct horse battery"},
    )
    assert login.status_code == 200
    assert login.json()["access_token"]


def test_register_duplicate_and_login_wrong_password(client: TestClient) -> None:
    _register(client)
    duplicate = client.post(
        "/auth/register",
        json={"email": "ada@example.com", "password": "another-password-1"},
    )
    assert duplicate.status_code == 409

    wrong = client.post(
        "/auth/login",
        json={"email": "ada@example.com", "password": "wrong-password-1"},
    )
    assert wrong.status_code == 401


def test_me_requires_valid_token(client: TestClient) -> None:
    assert client.get("/users/me").status_code == 401
    bad = client.get("/users/me", headers={"Authorization": "Bearer not-a-token"})
    assert bad.status_code == 401


def test_update_and_delete_me(client: TestClient) -> None:
    token = _register(client)["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    updated = client.patch("/users/me", json={"display_name": "Ada Lovelace"},
                           headers=headers)
    assert updated.status_code == 200
    assert updated.json()["display_name"] == "Ada Lovelace"

    assert client.delete("/users/me", headers=headers).status_code == 204
    # The token's user is gone, so it no longer authenticates.
    assert client.get("/users/me", headers=headers).status_code == 401
