"""Pending operator registration; activation is restricted to the owner's CLI."""

import asyncio

from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import User

PASSWORD_HASH = PasswordHash.recommended()


async def register_operator(db: AsyncSession, username: str, password: str) -> None:
    """Create an inactive operator, leaving existing credentials and roles untouched.

    Always hash before the conflict-safe insert. The public response does not reveal
    whether the normalized username already exists. Registration grants no session,
    live inference, or approval privileges.
    """
    encoded_password = await asyncio.to_thread(PASSWORD_HASH.hash, password)
    await db.execute(
        insert(User)
        .values(
            username=username,
            password_hash=encoded_password,
            role="operator",
            is_active=False,
        )
        .on_conflict_do_nothing(index_elements=[User.username])
    )
    await db.commit()


async def activate_operator(db: AsyncSession, username: str) -> None:
    """Activate only an existing operator after owner review; never change its role."""
    user = await db.scalar(select(User).where(User.username == username).with_for_update())
    if user is None or user.role != "operator":
        raise ValueError("An existing operator username is required for activation.")
    user.is_active = True
    await db.commit()
