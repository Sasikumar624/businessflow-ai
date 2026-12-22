"""Async PostgreSQL engine and request-scoped sessions."""

import asyncio
import logging
from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.sql import text

from app.core.config import get_settings
from app.db import (
    models,  # noqa: F401 - register metadata models
    workspace_models,  # noqa: F401 - register workspace tables
)

EXPECTED_SCHEMA_REVISION = "0006_customer_workspace"
logger = logging.getLogger(__name__)


class Database:
    """Lazily create a small async connection pool for the configured database."""

    def __init__(self) -> None:
        url = get_settings().database_url
        self._engine = (
            create_async_engine(
                url,
                pool_size=2,
                max_overflow=0,
                pool_timeout=10,
                pool_pre_ping=True,
                connect_args={"connect_timeout": 5},
            )
            if url
            else None
        )
        self._sessions = (
            async_sessionmaker(self._engine, expire_on_commit=False) if self._engine else None
        )

    @property
    def configured(self) -> bool:
        return self._engine is not None

    @property
    def session_factory(self) -> async_sessionmaker[AsyncSession]:
        """Expose the scoped session factory to trusted service and CLI code."""
        if self._sessions is None:
            raise RuntimeError("DATABASE_URL is not configured")
        return self._sessions

    async def is_ready(self) -> bool:
        """Check connectivity and that Alembic has applied the expected schema."""
        if self._engine is None:
            return False
        try:
            async with asyncio.timeout(4):
                async with self._engine.connect() as connection:
                    ready = await connection.scalar(
                        text(
                            "SELECT version_num = :revision "
                            "AND to_regclass('checkpoints') IS NOT NULL "
                            "AND to_regclass('checkpoint_blobs') IS NOT NULL "
                            "AND to_regclass('checkpoint_writes') IS NOT NULL "
                            "FROM alembic_version LIMIT 1"
                        ),
                        {"revision": EXPECTED_SCHEMA_REVISION},
                    )
            return ready is True
        except Exception as error:
            logger.warning("Database readiness check failed: %s", type(error).__name__)
            return False

    async def session(self) -> AsyncIterator[AsyncSession]:
        """Yield a request-scoped session; callers own transaction boundaries."""
        if self._sessions is None:
            raise RuntimeError("DATABASE_URL is not configured")
        async with self._sessions() as session:
            yield session

    async def dispose(self) -> None:
        if self._engine is not None:
            await self._engine.dispose()


database = Database()


async def get_db_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding one database session per request."""
    async for session in database.session():
        yield session
