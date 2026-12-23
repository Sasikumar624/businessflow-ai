"""Provision private operator accounts on an explicitly selected local or hosted database."""

import argparse
import asyncio
import re
import sys
from getpass import getpass

from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.db.models import User
from app.db.session import database
from app.services.accounts import activate_operator

USERNAME_PATTERN = re.compile(r"^[a-z0-9._-]{3,64}$")
PASSWORD_HASH = PasswordHash.recommended()


async def create_user(username: str, role: str, password: str) -> None:
    """Insert a private user with an Argon2 password hash."""
    settings = get_settings()
    try:
        settings.account_provisioning_url()
    except ValueError as error:
        raise SystemExit(str(error)) from error
    if not database.configured:
        raise SystemExit("DATABASE_URL must be configured before provisioning an account.")
    normalized_username = username.strip().lower()
    if not USERNAME_PATTERN.fullmatch(normalized_username):
        raise SystemExit(
            "Username must be 3–64 lowercase letters, numbers, dots, underscores, or hyphens."
        )
    if role not in {"operator", "approver"}:
        raise SystemExit("Role must be operator or approver.")

    async with database.session_factory() as db:
        existing = await db.scalar(select(User.id).where(User.username == normalized_username))
        if existing is not None:
            raise SystemExit("That username already exists.")
        db.add(
            User(
                username=normalized_username,
                role=role,
                password_hash=PASSWORD_HASH.hash(password),
            )
        )
        try:
            await db.commit()
        except IntegrityError as error:
            await db.rollback()
            raise SystemExit(
                "Could not create the account; the username may already exist."
            ) from error


async def activate_user(username: str) -> None:
    """Require an explicit trusted database target before owner-controlled activation."""
    try:
        get_settings().account_provisioning_url()
    except ValueError as error:
        raise SystemExit(str(error)) from error
    async with database.session_factory() as db:
        try:
            await activate_operator(db, username.strip().lower())
        except ValueError as error:
            raise SystemExit(str(error)) from error


def main() -> None:
    """Read account credentials without echoing them or placing them in arguments."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create-user", help="create a private operator or approver")
    create.add_argument("--username", required=True)
    create.add_argument("--role", choices=["operator", "approver"], required=True)
    activate = commands.add_parser("activate-operator", help="activate a reviewed operator signup")
    activate.add_argument("--username", required=True)
    args = parser.parse_args()

    if args.command == "activate-operator":
        activation = activate_user(args.username)
        if sys.platform == "win32":
            asyncio.run(activation, loop_factory=asyncio.SelectorEventLoop)
        else:
            asyncio.run(activation)
        print("Operator account activated. Independent plan approval is still required.")
        return

    password = getpass("New account password (12–128 characters): ")
    confirmation = getpass("Confirm password: ")
    if password != confirmation:
        raise SystemExit("Passwords did not match.")
    if not 12 <= len(password) <= 128:
        raise SystemExit("Password must be 12–128 characters.")

    coroutine = create_user(args.username, args.role, password)
    if sys.platform == "win32":
        asyncio.run(coroutine, loop_factory=asyncio.SelectorEventLoop)
    else:
        asyncio.run(coroutine)
    password = ""
    confirmation = ""
    print("Private account created with an Argon2 password hash.")


if __name__ == "__main__":
    main()
