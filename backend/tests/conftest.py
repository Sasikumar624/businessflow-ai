"""Force every backend test onto the explicitly configured isolated test DB."""

import asyncio
import os
import sys
from collections.abc import Coroutine, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings

test_database_url = Settings().isolated_test_url()
os.environ["DATABASE_URL"] = test_database_url
os.environ["DATABASE_TARGET"] = "test"
os.environ["APP_ENV"] = "test"
get_settings.cache_clear()

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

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
