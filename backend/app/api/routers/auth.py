"""Private login and isolated replay-demo session endpoints."""

import secrets
import time
from collections import OrderedDict
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal, cast
from uuid import uuid4

from fastapi import APIRouter, Depends, Request, Response, status
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import AuthContext, get_auth_context, require_allowed_origin, require_csrf
from app.api.schemas.auth import AuthResponse, LoginRequest, MeResponse
from app.core.config import get_settings
from app.core.errors import ApiError
from app.core.security import (
    DEMO_SESSION_TTL_SECONDS,
    SESSION_COOKIE_NAME,
    SESSION_TTL_SECONDS,
    create_session_token,
    csrf_token_for_session,
    hash_session_token,
)
from app.db.models import User, UserSession
from app.db.session import get_db_session

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
DbSession = Annotated[AsyncSession, Depends(get_db_session)]
CurrentAuth = Annotated[AuthContext, Depends(get_auth_context)]

PASSWORD_HASH = PasswordHash.recommended()
DUMMY_PASSWORD_HASH = PASSWORD_HASH.hash(secrets.token_urlsafe(32))


class WindowRateLimiter:
    """Small bounded per-process limiter for local single-worker endpoints."""

    def __init__(self, limit: int, window_seconds: int, max_keys: int = 2048) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self.max_keys = max_keys
        self._buckets: OrderedDict[str, tuple[float, int]] = OrderedDict()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        bucket = self._buckets.get(key)
        if bucket is None or now - bucket[0] >= self.window_seconds:
            self._buckets.pop(key, None)
            if len(self._buckets) >= self.max_keys:
                self._buckets.popitem(last=False)
            self._buckets[key] = (now, 1)
            return True
        if bucket[1] >= self.limit:
            return False
        self._buckets.move_to_end(key)
        self._buckets[key] = (bucket[0], bucket[1] + 1)
        return True


LOGIN_LIMITER = WindowRateLimiter(limit=10, window_seconds=15 * 60)
DEMO_LIMITER = WindowRateLimiter(limit=5, window_seconds=60 * 60)


def client_key(request: Request) -> str:
    """Use the direct client address; do not trust arbitrary forwarded headers."""
    return request.client.host if request.client is not None else "unknown"


def set_session_cookie(response: Response, token: str, max_age: int) -> None:
    """Set the opaque session bearer with conservative browser cookie flags."""
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=max_age,
        httponly=True,
        secure=get_settings().secure_cookies,
        samesite="lax",
        path="/",
    )
    response.headers["Cache-Control"] = "no-store"


def session_response(session: UserSession, raw_token: str) -> AuthResponse:
    is_demo = session.role == "demo"
    return AuthResponse(
        session_id=session.id,
        role=session.role,  # type: ignore[arg-type]
        mode=cast(Literal["replay", "live"], session.mode),
        expires_at=session.expires_at,
        is_demo=is_demo,
        simulated_approval=is_demo,
        csrf_token=csrf_token_for_session(raw_token),
    )


@router.post("/login", response_model=AuthResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: DbSession,
) -> AuthResponse:
    """Authenticate a pre-provisioned account and rotate to a new session token."""
    require_allowed_origin(request)
    if not LOGIN_LIMITER.allow(client_key(request)):
        raise ApiError(429, "login_rate_limited", "Too many login attempts. Try again later.")

    user = await db.scalar(select(User).where(User.username == payload.username))
    encoded_hash = user.password_hash if user is not None else DUMMY_PASSWORD_HASH
    try:
        password_matches = PASSWORD_HASH.verify(payload.password, encoded_hash)
    except Exception:
        password_matches = False
    if user is None or not user.is_active or not password_matches:
        raise ApiError(401, "invalid_credentials", "Username or password is incorrect.")

    previous_token = request.cookies.get(SESSION_COOKIE_NAME)
    if previous_token:
        previous_session = await db.scalar(
            select(UserSession).where(
                UserSession.token_hash == hash_session_token(previous_token),
                UserSession.revoked_at.is_(None),
            )
        )
        if previous_session is not None:
            previous_session.revoked_at = datetime.now(UTC)

    now = datetime.now(UTC)
    raw_token = create_session_token()
    user_session = UserSession(
        id=uuid4(),
        token_hash=hash_session_token(raw_token),
        user_id=user.id,
        role=user.role,
        scope_id=uuid4(),
        mode=get_settings().llm_mode,
        expires_at=now + timedelta(seconds=SESSION_TTL_SECONDS),
    )
    db.add(user_session)
    await db.commit()
    await db.refresh(user_session)
    set_session_cookie(response, raw_token, SESSION_TTL_SECONDS)
    return session_response(user_session, raw_token)


@router.post("/demo", response_model=AuthResponse)
async def create_demo_session(
    request: Request,
    response: Response,
    db: DbSession,
) -> AuthResponse:
    """Create a short-lived isolated replay session with simulated approval."""
    require_allowed_origin(request)
    if not DEMO_LIMITER.allow(client_key(request)):
        raise ApiError(429, "demo_rate_limited", "Too many demo sessions. Try again later.")

    now = datetime.now(UTC)
    raw_token = create_session_token()
    user_session = UserSession(
        id=uuid4(),
        token_hash=hash_session_token(raw_token),
        user_id=None,
        role="demo",
        scope_id=uuid4(),
        mode="replay",
        expires_at=now + timedelta(seconds=DEMO_SESSION_TTL_SECONDS),
    )
    db.add(user_session)
    await db.commit()
    await db.refresh(user_session)
    set_session_cookie(response, raw_token, DEMO_SESSION_TTL_SECONDS)
    return session_response(user_session, raw_token)


@router.get("/me", response_model=MeResponse)
async def current_session(auth: CurrentAuth, response: Response) -> MeResponse:
    """Return server-calculated mode and permission indicators for this session."""
    is_demo = auth.is_demo
    response.headers["Cache-Control"] = "no-store"
    return MeResponse(
        session_id=auth.session.id,
        role=auth.role,  # type: ignore[arg-type]
        mode=cast(Literal["replay", "live"], auth.session.mode),
        expires_at=auth.session.expires_at,
        is_demo=is_demo,
        simulated_approval=is_demo,
        csrf_token=csrf_token_for_session(auth.raw_token),
        can_create_runs=True,
        can_approve=is_demo or auth.role == "approver",
        can_use_live=(
            auth.role in {"operator", "approver"}
            and auth.session.mode == "live"
            and get_settings().llm_live_enabled
        ),
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request, response: Response, auth: CurrentAuth, db: DbSession
) -> Response:
    """Revoke the current server-side session after CSRF and origin checks."""
    require_csrf(request, auth)
    auth.session.revoked_at = datetime.now(UTC)
    await db.commit()
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        secure=get_settings().secure_cookies,
        httponly=True,
        samesite="lax",
    )
    response.headers["Cache-Control"] = "no-store"
    response.status_code = status.HTTP_204_NO_CONTENT
    return response
