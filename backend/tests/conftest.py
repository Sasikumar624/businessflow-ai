"""Force every backend test onto the explicitly configured isolated test DB."""

import asyncio
import os
import sys
from collections.abc import Coroutine, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.config import Settings, get_settings

test_database_url = Settings().isolated_test_url()
os.environ["DATABASE_URL"] = test_database_url
os.environ["DATABASE_TARGET"] = "test"
os.environ["APP_ENV"] = "test"
get_settings.cache_clear()

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from app.db.models import LlmQuotaBucket  # noqa: E402
from app.db.session import database  # noqa: E402
from app.main import app  # noqa: E402

TEST_ORIGIN = "http://127.0.0.1:3000"


def run_db[T](coroutine: Coroutine[Any, Any, T]) -> T:
    """Run a short DB fixture operation on a psycopg-compatible event loop."""

    async def run_and_dispose() -> T:
        try:
            return await coroutine
        finally:
            await database.dispose()

    if sys.platform == "win32":
        return asyncio.run(run_and_dispose(), loop_factory=asyncio.SelectorEventLoop)
    return asyncio.run(run_and_dispose())


@pytest.fixture
def client() -> Iterator[TestClient]:
    """Start the ASGI app using the isolated test database settings."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def preserve_global_quota() -> Iterator[None]:
    """Prove quota tests preserve unrelated reservations, including evaluation history."""
    marker = datetime(2000, 1, 1, tzinfo=UTC) + timedelta(seconds=uuid4().int % 315_360_000)

    async def snapshot() -> list[tuple[str, datetime, int, int]]:
        async with database.session_factory() as db:
            rows = await db.execute(
                select(
                    LlmQuotaBucket.bucket_kind,
                    LlmQuotaBucket.window_start,
                    LlmQuotaBucket.request_count,
                    LlmQuotaBucket.reserved_tokens,
                )
                .where(LlmQuotaBucket.bucket_key == "all")
                .order_by(LlmQuotaBucket.bucket_kind, LlmQuotaBucket.window_start)
            )
            return [tuple(row) for row in rows]

    async def seed() -> None:
        async with database.session_factory() as db:
            db.add(
                LlmQuotaBucket(
                    bucket_kind="global_day",
                    bucket_key="all",
                    window_start=marker,
                    request_count=7,
                    reserved_tokens=14_336,
                )
            )
            await db.commit()

    async def clean() -> None:
        async with database.session_factory() as db:
            await db.execute(
                delete(LlmQuotaBucket).where(
                    LlmQuotaBucket.bucket_kind == "global_day",
                    LlmQuotaBucket.bucket_key == "all",
                    LlmQuotaBucket.window_start == marker,
                )
            )
            await db.commit()

    run_db(seed())
    before = run_db(snapshot())
    try:
        yield
        assert run_db(snapshot()) == before, "Quota test altered unrelated global reservations"
    finally:
        run_db(clean())
