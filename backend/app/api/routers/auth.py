"""Private login and isolated replay-demo session endpoints."""

import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal, cast
from uuid import uuid4

from fastapi import APIRouter, Depends, Request, Response, status
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import AuthContext, get_auth_context, require_allowed_origin, require_csrf
from app.api.schemas.auth import (
    AuthResponse,
    LoginRequest,
    MeResponse,
    RegisterRequest,
    RegistrationResponse,
)
from app.core.config import get_settings
from app.core.errors import ApiError
from app.core.rate_limit import WindowRateLimiter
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
from app.services.accounts import register_operator

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
DbSession = Annotated[AsyncSession, Depends(get_db_session)]
CurrentAuth = Annotated[AuthContext, Depends(get_auth_context)]

PASSWORD_HASH = PasswordHash.recommended()
DUMMY_PASSWORD_HASH = PASSWORD_HASH.hash(secrets.token_urlsafe(32))


LOGIN_LIMITER = WindowRateLimiter(limit=10, window_seconds=15 * 60)
DEMO_LIMITER = WindowRateLimiter(limit=5, window_seconds=60 * 60)
REGISTRATION_LIMITER = WindowRateLimiter(limit=5, window_seconds=60 * 60)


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


@router.post("/register", response_model=RegistrationResponse, status_code=status.HTTP_202_ACCEPTED)
async def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: DbSession,
) -> RegistrationResponse:
    """Accept a bounded operator signup; the workspace owner must activate it."""
    require_allowed_origin(request)
    if not REGISTRATION_LIMITER.allow(client_key(request)):
        raise ApiError(
            429, "registration_rate_limited", "Too many account requests. Try again later."
        )
    await register_operator(db, payload.username, payload.password)
    response.headers["Cache-Control"] = "no-store"
    return RegistrationResponse()


@router.post("/login", response_model=AuthResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: DbSession,
) -> AuthResponse:
    """Authenticate an active account and rotate to a new session token."""
    require_allowed_origin(request)
    if not LOGIN_LIMITER.allow(client_key(request)):
        raise ApiError(429, "login_rate_limited", "Too many login attempts. Try again later.")

    user = await db.scalar(select(User).where(User.username == payload.username))
    encoded_hash = user.password_hash if user is not None else DUMMY_PASSWORD_HASH
    try:
        password_matches = PASSWORD_HASH.verify(payload.password, encoded_hash)
    except Exception:
        password_matches = False
    if user is None or not password_matches:
        raise ApiError(401, "invalid_credentials", "Username or password is incorrect.")
    if payload.expected_role is not None and user.role != payload.expected_role:
        raise ApiError(
            403,
            "login_role_mismatch",
            "This account uses the other sign-in tab. Switch tabs and sign in again.",
        )
    if not user.is_active:
        raise ApiError(
            403,
            "account_inactive",
            "This account is not active. Ask the workspace owner for access.",
        )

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
        scope_id=user.id,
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
        can_create_runs=(
            (auth.role in {"operator", "demo"} and auth.session.mode == "replay")
            or (
                auth.role == "operator"
                and auth.session.mode == "live"
                and get_settings().llm_mode == "live"
                and get_settings().llm_live_enabled
            )
        ),
        can_approve=auth.role == "approver",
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
