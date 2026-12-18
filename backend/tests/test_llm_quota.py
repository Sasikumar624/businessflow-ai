"""Atomic quota reservation integration against the isolated PostgreSQL test DB."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import delete, select

from app.db.models import LlmQuotaBucket
from app.db.session import database
from app.llm.errors import PlannerQuotaExceededError
from app.services.llm_quota import reserve_live_attempt
from tests.conftest import run_db


@pytest.mark.usefixtures("preserve_global_quota")
def test_session_hour_cap_is_atomic() -> None:
    session_id = uuid4()
    # Synthetic future windows never consume or delete retained live-evaluation quota.
    start = datetime(2200, 1, 1, tzinfo=UTC) + timedelta(days=session_id.int % 100_000)

    async def exercise() -> tuple[int, int]:
        try:
            async with database.session_factory() as db:
                for minute in (0, 0, 0, 1, 1):
                    await reserve_live_attempt(
                        db, session_id=session_id, now=start + timedelta(minutes=minute)
                    )
                with pytest.raises(PlannerQuotaExceededError):
                    await reserve_live_attempt(
                        db, session_id=session_id, now=start + timedelta(minutes=2)
                    )
                session_count = await db.scalar(
                    select(LlmQuotaBucket.request_count).where(
                        LlmQuotaBucket.bucket_kind == "session_hour",
                        LlmQuotaBucket.bucket_key == str(session_id),
                    )
                )
                global_count = await db.scalar(
                    select(LlmQuotaBucket.request_count).where(
                        LlmQuotaBucket.bucket_kind == "global_day",
                        LlmQuotaBucket.bucket_key == "all",
                        LlmQuotaBucket.window_start == start,
                    )
                )
                return int(session_count or 0), int(global_count or 0)
        finally:
            async with database.session_factory() as cleanup:
                await cleanup.execute(
                    delete(LlmQuotaBucket).where(
                        (LlmQuotaBucket.bucket_key == str(session_id))
                        | (
                            (LlmQuotaBucket.bucket_key == "all")
                            & (LlmQuotaBucket.window_start >= start)
                            & (LlmQuotaBucket.window_start < start + timedelta(days=1))
                        )
                    )
                )
                await cleanup.commit()

    session_count, global_count = run_db(exercise())
    assert session_count == 5
    assert global_count == 5
