"""Operator registration and owner activation on the isolated PostgreSQL target."""

from collections.abc import Iterator
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pwdlib import PasswordHash
from sqlalchemy import delete, select

from app.api.routers import auth as auth_router
from app.core.rate_limit import WindowRateLimiter
from app.db.models import User, UserSession
from app.db.session import database
from tests.conftest import TEST_ORIGIN, run_db

PASSWORD = " Synthetic-Registration-2026 "


@pytest.fixture
def registration_username(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """Isolate throttles and remove only this test's synthetic account/sessions."""
    monkeypatch.setattr(auth_router, "LOGIN_LIMITER", WindowRateLimiter(20, 900))
    monkeypatch.setattr(auth_router, "REGISTRATION_LIMITER", WindowRateLimiter(5, 3600))
    username = f"signup-{uuid4().hex[:16]}"
    yield username

    async def clean() -> None:
        async with database.session_factory() as db:
            user_id = await db.scalar(select(User.id).where(User.username == username))
            if user_id is not None:
                await db.execute(delete(UserSession).where(UserSession.user_id == user_id))
                await db.execute(delete(User).where(User.id == user_id))
                await db.commit()

    run_db(clean())


def test_registration_stays_inactive_until_owner_activation(
    client: TestClient, registration_username: str
) -> None:
    response = client.post(
        "/api/v1/auth/register",
        headers={"Origin": TEST_ORIGIN},
        json={"username": f" {registration_username.upper()} ", "password": PASSWORD},
    )
    assert response.status_code == 202
    assert response.json()["status"] == "pending_activation"
    assert "set-cookie" not in response.headers
    assert client.get("/api/v1/auth/me").status_code == 401

    async def inspect() -> None:
        async with database.session_factory() as db:
            user = await db.scalar(select(User).where(User.username == registration_username))
            assert user is not None
            assert user.role == "operator" and not user.is_active
            assert user.password_hash != PASSWORD
            assert PasswordHash.recommended().verify(PASSWORD, user.password_hash)
            assert (
                await db.scalar(select(UserSession.id).where(UserSession.user_id == user.id))
                is None
            )

    run_db(inspect())
    login_payload = {"username": registration_username, "password": PASSWORD}
    pending = client.post("/api/v1/auth/login", headers={"Origin": TEST_ORIGIN}, json=login_payload)
    assert pending.status_code == 403
    assert pending.json()["error"]["code"] == "account_inactive"

    from app.services.accounts import activate_operator

    async def activate() -> None:
        async with database.session_factory() as db:
            await activate_operator(db, registration_username)

    run_db(activate())
    login = client.post("/api/v1/auth/login", headers={"Origin": TEST_ORIGIN}, json=login_payload)
    assert login.status_code == 200
    assert login.json()["role"] == "operator"
    assert client.get("/api/v1/auth/me").json()["can_approve"] is False
    # Password whitespace is significant, including after registration.
    wrong = client.post(
        "/api/v1/auth/login",
        headers={"Origin": TEST_ORIGIN},
        json={"username": registration_username, "password": PASSWORD.strip()},
    )
    assert wrong.status_code == 401


@pytest.mark.parametrize(
    "extra",
    [
        {"role": "approver"},
        {"is_active": True},
        {"mode": "live"},
        {"expected_role": "operator"},
        {"expected_role": "approver"},
    ],
)
def test_registration_cannot_choose_privileges(
    client: TestClient, registration_username: str, extra: dict[str, object]
) -> None:
    response = client.post(
        "/api/v1/auth/register",
        headers={"Origin": TEST_ORIGIN},
        json={"username": registration_username, "password": PASSWORD, **extra},
    )
    assert response.status_code == 422
    assert "set-cookie" not in response.headers


@pytest.mark.parametrize("origin", [None, "https://attacker.example"])
def test_registration_rejects_untrusted_origin(
    client: TestClient, registration_username: str, origin: str | None
) -> None:
    response = client.post(
        "/api/v1/auth/register",
        headers={"Origin": origin} if origin else {},
        json={"username": registration_username, "password": PASSWORD},
    )
    assert response.status_code == 403


@pytest.mark.parametrize("password", ["short", "x" * 129])
def test_registration_rejects_invalid_password_length(
    client: TestClient, registration_username: str, password: str
) -> None:
    response = client.post(
        "/api/v1/auth/register",
        headers={"Origin": TEST_ORIGIN},
        json={"username": registration_username, "password": password},
    )
    assert response.status_code == 422


def test_duplicate_registration_does_not_replace_password_or_reveal_account(
    client: TestClient, registration_username: str
) -> None:
    async def seed() -> None:
        async with database.session_factory() as db:
            db.add(User(username=registration_username, role="approver", password_hash="unchanged"))
            await db.commit()

    run_db(seed())
    response = client.post(
        "/api/v1/auth/register",
        headers={"Origin": TEST_ORIGIN},
        json={"username": registration_username, "password": PASSWORD},
    )
    assert response.status_code == 202
    assert response.json()["status"] == "pending_activation"

    async def inspect() -> None:
        async with database.session_factory() as db:
            user = await db.scalar(select(User).where(User.username == registration_username))
            assert user is not None
            assert user.password_hash == "unchanged"
            assert user.role == "approver" and user.is_active

    run_db(inspect())


def test_registration_is_rate_limited_before_creating_account(
    client: TestClient, registration_username: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(auth_router, "REGISTRATION_LIMITER", WindowRateLimiter(1, 3600))
    for expected in (202, 429):
        response = client.post(
            "/api/v1/auth/register",
            headers={"Origin": TEST_ORIGIN},
            json={"username": registration_username, "password": PASSWORD},
        )
        assert response.status_code == expected


def test_activation_does_not_grant_approver_access(registration_username: str) -> None:
    from app.services.accounts import activate_operator

    async def check() -> None:
        async with database.session_factory() as db:
            db.add(
                User(
                    username=registration_username,
                    role="approver",
                    password_hash="unchanged",
                    is_active=False,
                )
            )
            await db.commit()
            with pytest.raises(ValueError, match="operator"):
                await activate_operator(db, registration_username)

    run_db(check())
