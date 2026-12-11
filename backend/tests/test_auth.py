"""Authorization smoke tests using only the isolated PostgreSQL test database."""

from collections.abc import Iterator
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from pwdlib import PasswordHash
from sqlalchemy import delete

from app.db.models import User, UserSession
from app.db.session import database
from tests.conftest import TEST_ORIGIN, run_db

SYNTHETIC_PASSWORD = "Synthetic-Account-Password-2026"
PASSWORD_HASH = PasswordHash.recommended()


@pytest.fixture(params=["operator", "approver"])
def private_user(request: pytest.FixtureRequest) -> Iterator[tuple[str, str, str, UUID]]:
    """Provision a synthetic role in PostgreSQL and remove its rows afterward."""
    role = str(request.param)
    username = f"auth-{role}-{uuid4().hex[:12]}"

    async def seed() -> UUID:
        async with database.session_factory() as db:
            user = User(
                username=username,
                role=role,
                password_hash=PASSWORD_HASH.hash(SYNTHETIC_PASSWORD),
            )
            db.add(user)
            await db.commit()
            return user.id

    user_id = run_db(seed())
    yield username, SYNTHETIC_PASSWORD, role, user_id

    async def clean() -> None:
        async with database.session_factory() as db:
            await db.execute(delete(UserSession).where(UserSession.user_id == user_id))
            await db.execute(delete(User).where(User.id == user_id))
            await db.commit()

    run_db(clean())


def test_anonymous_requests_are_denied(client: TestClient) -> None:
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "authentication_required"


def test_private_login_uses_server_role_and_csrf(private_user, client: TestClient) -> None:
    username, password, role, _ = private_user
    response = client.post(
        "/api/v1/auth/login",
        headers={"Origin": TEST_ORIGIN},
        json={"username": username, "password": password},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["role"] == role
    assert payload["mode"] == "replay"
    assert payload["is_demo"] is False
    assert payload["simulated_approval"] is False
    assert bool(payload["csrf_token"])
    assert "session_token" not in payload
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie

    current = client.get("/api/v1/auth/me")
    assert current.status_code == 200
    assert current.json()["role"] == role
    assert current.json()["can_approve"] == (role == "approver")
    assert current.json()["can_use_live"] is False

    missing_csrf = client.post("/api/v1/auth/logout", headers={"Origin": TEST_ORIGIN})
    assert missing_csrf.status_code == 403
    assert missing_csrf.json()["error"]["code"] == "csrf_failed"

    logout = client.post(
        "/api/v1/auth/logout",
        headers={"Origin": TEST_ORIGIN, "X-CSRF-Token": payload["csrf_token"]},
    )
    assert logout.status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401


def test_demo_session_isolated_replay_with_simulated_approval(client: TestClient) -> None:
    response = client.post("/api/v1/auth/demo", headers={"Origin": TEST_ORIGIN})
    assert response.status_code == 200
    payload = response.json()
    assert payload["role"] == "demo"
    assert payload["mode"] == "replay"
    assert payload["is_demo"] is True
    assert payload["simulated_approval"] is True

    current = client.get("/api/v1/auth/me")
    assert current.status_code == 200
    assert current.json()["can_approve"] is True
    assert current.json()["can_use_live"] is False
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie

    logout = client.post(
        "/api/v1/auth/logout",
        headers={"Origin": TEST_ORIGIN, "X-CSRF-Token": payload["csrf_token"]},
    )
    assert logout.status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401


def test_auth_mutation_rejects_untrusted_origin(client: TestClient) -> None:
    response = client.post(
        "/api/v1/auth/demo", headers={"Origin": "https://attacker.example"}
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "origin_not_allowed"
