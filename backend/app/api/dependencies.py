"""Authentication and request-origin dependencies shared by API routers."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import ApiError
from app.core.security import SESSION_COOKIE_NAME, csrf_token_matches, hash_session_token
from app.db.models import User, UserSession
from app.db.session import get_db_session

DbSession = Annotated[AsyncSession, Depends(get_db_session)]


@dataclass(frozen=True)
class AuthContext:
    """Validated server session and its trusted principal."""

    session: UserSession
    user: User | None
    raw_token: str

    @property
    def role(self) -> str:
        return self.session.role

    @property
    def is_demo(self) -> bool:
        return self.session.role == "demo"


def require_allowed_origin(request: Request) -> None:
    """Reject missing or untrusted Origin headers on authentication mutations."""
    origin = request.headers.get("origin")
    if origin is None or origin not in get_settings().allowed_origins():
        raise ApiError(403, "origin_not_allowed", "Request origin is not allowed.")


def require_csrf(request: Request, context: AuthContext) -> None:
    """Require both exact-origin and session-bound CSRF validation."""
    require_allowed_origin(request)
    submitted = request.headers.get("x-csrf-token")
    if not csrf_token_matches(context.raw_token, submitted):
        raise ApiError(403, "csrf_failed", "CSRF validation failed.")


async def get_auth_context(request: Request, db: DbSession) -> AuthContext:
    """Resolve an unexpired cookie to a server-side session and active user."""
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    if raw_token is None or len(raw_token) > 128:
        raise ApiError(401, "authentication_required", "Authentication is required.")

    user_session = await db.scalar(
        select(UserSession).where(
            UserSession.token_hash == hash_session_token(raw_token),
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > datetime.now(UTC),
        )
    )
    if user_session is None:
        raise ApiError(401, "authentication_required", "Authentication is required.")

    if user_session.role == "demo":
        if user_session.user_id is not None or user_session.mode != "replay":
            raise ApiError(401, "authentication_required", "Authentication is required.")
        return AuthContext(session=user_session, user=None, raw_token=raw_token)

    if user_session.role not in {"operator", "approver"} or user_session.user_id is None:
        raise ApiError(401, "authentication_required", "Authentication is required.")
    user = await db.scalar(
        select(User).where(User.id == user_session.user_id, User.is_active.is_(True))
    )
    if user is None or user.role != user_session.role:
        raise ApiError(401, "authentication_required", "Authentication is required.")
    return AuthContext(session=user_session, user=user, raw_token=raw_token)
