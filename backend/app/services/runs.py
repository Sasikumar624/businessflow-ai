"""Session-scoped operations for the initial queued run foundation."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Run, UserSession


class SessionUnavailableError(Exception):
    """The trusted server-side session scope is missing, expired, or revoked."""


async def create_queued_run(session: AsyncSession, *, session_id: UUID) -> Run:
    """Create a queued run only under an active, server-authenticated session."""
    owner = await session.scalar(
        select(UserSession).where(
            UserSession.id == session_id,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > datetime.now(UTC),
        )
    )
    if owner is None:
        raise SessionUnavailableError("The session is unavailable")

    run = Run(session_id=owner.id, mode=owner.mode)
    session.add(run)
    await session.commit()
    await session.refresh(run)
    return run


async def read_scoped_run(
    session: AsyncSession, *, session_id: UUID, run_id: UUID
) -> Run | None:
    """Read a run only when its owning server session matches the trusted scope."""
    return await session.scalar(
        select(Run).where(Run.id == run_id, Run.session_id == session_id)
    )
