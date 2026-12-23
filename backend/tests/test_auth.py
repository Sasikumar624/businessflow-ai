"""Authorization smoke tests using only the isolated PostgreSQL test database."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from pwdlib import PasswordHash
from sqlalchemy import delete, select

from app.api.routers import auth as auth_router
from app.core.config import Settings
from app.core.rate_limit import WindowRateLimiter
from app.core.security import SESSION_COOKIE_NAME, create_session_token, hash_session_token
from app.db.models import User, UserSession
from app.db.session import database
from app.main import app
from tests.conftest import TEST_ORIGIN, run_db

SYNTHETIC_PASSWORD = "Synthetic-Account-Password-2026"
PASSWORD_HASH = PasswordHash.recommended()


@pytest.fixture(autouse=True)
def isolated_auth_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    """Do not let other tests consume this case's authentication attempt budget."""
    monkeypatch.setattr(auth_router, "LOGIN_LIMITER", WindowRateLimiter(10, 900))
    monkeypatch.setattr(auth_router, "DEMO_LIMITER", WindowRateLimiter(5, 3600))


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
    assert current.json()["can_create_runs"] == (role == "operator")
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


def test_login_rejects_client_supplied_role(private_user, client: TestClient) -> None:
    username, password, _, _ = private_user
    response = client.post(
        "/api/v1/auth/login",
        headers={"Origin": TEST_ORIGIN},
        json={"username": username, "password": password, "role": "approver"},
    )
    assert response.status_code == 422
    assert "set-cookie" not in response.headers
    assert client.get("/api/v1/auth/me").status_code == 401


def test_matching_sign_in_tab_uses_stored_role(private_user, client: TestClient) -> None:
    username, password, role, _ = private_user
    response = client.post(
        "/api/v1/auth/login",
        headers={"Origin": TEST_ORIGIN},
        json={"username": username, "password": password, "expected_role": role},
    )
    assert response.status_code == 200
    assert response.json()["role"] == role
    assert client.get("/api/v1/auth/me").json()["can_approve"] == (role == "approver")


def test_wrong_tab_does_not_create_or_revoke_session(private_user, client: TestClient) -> None:
    username, password, role, user_id = private_user
    credentials = {"username": username, "password": password}
    original = client.post("/api/v1/auth/login", headers={"Origin": TEST_ORIGIN}, json=credentials)
    assert original.status_code == 200
    token = client.cookies.get(SESSION_COOKIE_NAME)
    other_role = "approver" if role == "operator" else "operator"
    for supplied_password, expected in (("incorrect-password", 401), (password, 403)):
        response = client.post(
            "/api/v1/auth/login",
            headers={"Origin": TEST_ORIGIN},
            json={**credentials, "password": supplied_password, "expected_role": other_role},
        )
        assert response.status_code == expected
        assert response.json()["error"]["code"] == (
            "invalid_credentials" if expected == 401 else "login_role_mismatch"
        )
        assert "set-cookie" not in response.headers
    assert client.cookies.get(SESSION_COOKIE_NAME) == token
    assert client.get("/api/v1/auth/me").json()["role"] == role

    async def inspect() -> None:
        async with database.session_factory() as db:
            sessions = list(
                await db.scalars(select(UserSession).where(UserSession.user_id == user_id))
            )
            assert len(sessions) == 1
            assert sessions[0].revoked_at is None

    run_db(inspect())


@pytest.mark.parametrize("expected_role", ["demo", "admin", "", 1])
def test_invalid_sign_in_tab_is_rejected(private_user, client: TestClient, expected_role) -> None:
    username, password, _, _ = private_user
    response = client.post(
        "/api/v1/auth/login",
        headers={"Origin": TEST_ORIGIN},
        json={"username": username, "password": password, "expected_role": expected_role},
    )
    assert response.status_code == 422
    assert "set-cookie" not in response.headers


def test_correct_tab_does_not_activate_account(private_user, client: TestClient) -> None:
    username, password, role, user_id = private_user

    async def deactivate() -> None:
        async with database.session_factory() as db:
            user = await db.get(User, user_id)
            assert user is not None
            user.is_active = False
            await db.commit()

    run_db(deactivate())
    response = client.post(
        "/api/v1/auth/login",
        headers={"Origin": TEST_ORIGIN},
        json={"username": username, "password": password, "expected_role": role},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "account_inactive"
    assert "set-cookie" not in response.headers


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
    assert current.json()["can_approve"] is False
    assert current.json()["can_create_runs"] is True
    assert current.json()["can_use_live"] is False
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie

    second_demo = TestClient(app)
    second_response = second_demo.post("/api/v1/auth/demo", headers={"Origin": TEST_ORIGIN})
    assert second_response.status_code == 200
    second_payload = second_response.json()
    assert second_payload["session_id"] != payload["session_id"]

    async def scopes() -> tuple[UUID, UUID]:
        async with database.session_factory() as db:
            first_session = await db.scalar(
                select(UserSession).where(UserSession.id == payload["session_id"])
            )
            other_session = await db.scalar(
                select(UserSession).where(UserSession.id == second_payload["session_id"])
            )
            assert first_session is not None and other_session is not None
            return first_session.scope_id, other_session.scope_id

    first_scope, second_scope = run_db(scopes())
    assert first_scope != second_scope

    logout = client.post(
        "/api/v1/auth/logout",
        headers={"Origin": TEST_ORIGIN, "X-CSRF-Token": payload["csrf_token"]},
    )
    assert logout.status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401
    second_logout = second_demo.post(
        "/api/v1/auth/logout",
        headers={"Origin": TEST_ORIGIN, "X-CSRF-Token": second_payload["csrf_token"]},
    )
    assert second_logout.status_code == 204


def test_auth_mutation_rejects_untrusted_origin(client: TestClient) -> None:
    response = client.post("/api/v1/auth/demo", headers={"Origin": "https://attacker.example"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "origin_not_allowed"


@pytest.mark.parametrize("invalid_state", ["expired", "revoked", "role_mismatch"])
def test_auth_rejects_expired_revoked_or_role_tampered_session(
    private_user, client: TestClient, invalid_state: str
) -> None:
    _, _, role, user_id = private_user
    token = create_session_token()
    now = datetime.now(UTC)
    session_role = (
        ("approver" if role == "operator" else "operator")
        if invalid_state == "role_mismatch"
        else role
    )
    row = UserSession(
        token_hash=hash_session_token(token),
        user_id=user_id,
        role=session_role,
        scope_id=uuid4(),
        mode="replay",
        expires_at=(
            now - timedelta(seconds=1) if invalid_state == "expired" else now + timedelta(hours=1)
        ),
        revoked_at=now if invalid_state == "revoked" else None,
    )

    async def seed() -> None:
        async with database.session_factory() as db:
            db.add(row)
            await db.commit()

    run_db(seed())
    client.cookies.set(SESSION_COOKIE_NAME, token)
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "authentication_required"


def test_csrf_token_is_bound_to_its_own_session(private_user) -> None:
    username, password, _, _ = private_user
    first = TestClient(app)
    second = TestClient(app)
    first_auth = first.post(
        "/api/v1/auth/login",
        headers={"Origin": TEST_ORIGIN},
        json={"username": username, "password": password},
    ).json()
    second_auth = second.post(
        "/api/v1/auth/login",
        headers={"Origin": TEST_ORIGIN},
        json={"username": username, "password": password},
    ).json()
    response = second.post(
        "/api/v1/auth/logout",
        headers={"Origin": TEST_ORIGIN, "X-CSRF-Token": first_auth["csrf_token"]},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf_failed"
    valid = second.post(
        "/api/v1/auth/logout",
        headers={"Origin": TEST_ORIGIN, "X-CSRF-Token": second_auth["csrf_token"]},
    )
    assert valid.status_code == 204


def test_session_cookie_secure_flag_tracks_production_setting(monkeypatch) -> None:
    from fastapi import Response

    production = Settings(app_env="production", public_origin="https://demo.example")
    monkeypatch.setattr(auth_router, "get_settings", lambda: production)
    response = Response()
    auth_router.set_session_cookie(response, "synthetic-token", 60)
    cookie = response.headers["set-cookie"].lower()
    assert "secure" in cookie
    assert "httponly" in cookie
    assert "samesite=lax" in cookie

    development = Settings(app_env="development")
    monkeypatch.setattr(auth_router, "get_settings", lambda: development)
    local_response = Response()
    auth_router.set_session_cookie(local_response, "synthetic-token", 60)
    assert "secure" not in local_response.headers["set-cookie"].lower()
