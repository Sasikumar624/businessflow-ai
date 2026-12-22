"""Durable private ownership without trusting an expired authentication session."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Customer, Run, User, UserSession


async def record_owner(
    db: AsyncSession, session_id: UUID, *, lock: bool = False
) -> UserSession | None:
    """Resolve historical attribution; private ownership follows an active account.

    This is never an authentication function. Current HTTP callers must separately
    authenticate with get_auth_context. Demo ownership still expires with its session.
    """
    owner = await db.get(UserSession, session_id)
    if owner is None:
        return None
    if owner.role == "demo":
        return owner if owner.revoked_at is None and owner.expires_at > datetime.now(UTC) else None
    user_query = select(User).where(User.id == owner.user_id)
    if lock:
        user_query = user_query.with_for_update().execution_options(populate_existing=True)
    user = await db.scalar(user_query) if owner.user_id else None
    if user is None or not user.is_active or user.role != owner.role:
        return None
    return owner


async def owned_run(db: AsyncSession, session_id: UUID, run_id: UUID) -> Run | None:
    actor = await db.get(UserSession, session_id)
    if actor is None or actor.revoked_at is not None or actor.expires_at <= datetime.now(UTC):
        return None
    query = select(Run).join(UserSession, Run.session_id == UserSession.id).where(Run.id == run_id)
    if actor.role == "operator" and actor.user_id:
        query = query.where(UserSession.user_id == actor.user_id, UserSession.role == "operator")
    else:
        query = query.where(Run.session_id == actor.id)
    return await db.scalar(query)


async def duplicate_customer(db: AsyncSession, scope_id: UUID, email: str) -> bool:
    owner_id = await db.scalar(
        select(UserSession.user_id)
        .where(UserSession.scope_id == scope_id, UserSession.role == "operator")
        .limit(1)
    )
    scopes = select(UserSession.scope_id).where(UserSession.user_id == owner_id)
    query = select(Customer.id).where(Customer.contact_email == email)
    query = query.where(
        Customer.scope_id.in_(scopes) if owner_id else Customer.scope_id == scope_id
    )
    return await db.scalar(query.limit(1)) is not None
