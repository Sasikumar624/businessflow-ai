"""Atomic PostgreSQL reservations for the bounded live-model allowance."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import and_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import LlmQuotaBucket
from app.llm.errors import PlannerQuotaExceededError

RESERVED_TOKENS_PER_ATTEMPT = 2048


def _window(now: datetime, period: timedelta) -> datetime:
    seconds = int(period.total_seconds())
    epoch = int(now.timestamp())
    return datetime.fromtimestamp(epoch - epoch % seconds, UTC)


async def reserve_live_attempt(
    db: AsyncSession,
    *,
    session_id: UUID,
    now: datetime | None = None,
    reserved_tokens: int = RESERVED_TOKENS_PER_ATTEMPT,
) -> None:
    """Reserve session/hour and process/day/minute caps in one transaction."""
    current = now or datetime.now(UTC)
    if reserved_tokens < RESERVED_TOKENS_PER_ATTEMPT or reserved_tokens > 8000:
        raise PlannerQuotaExceededError(
            "The request exceeds the conservative per-minute token allowance"
        )
    buckets = [
        ("session_hour", str(session_id), _window(current, timedelta(hours=1)), 5, None),
        ("global_day", "all", _window(current, timedelta(days=1)), 40, 200_000),
        ("global_minute", "all", _window(current, timedelta(minutes=1)), None, 8_000),
    ]
    async with db.begin():
        for kind, key, start, request_limit, token_limit in buckets:
            values = {
                "bucket_kind": kind,
                "bucket_key": key,
                "window_start": start,
                "request_count": 1,
                "reserved_tokens": reserved_tokens,
            }
            statement = insert(LlmQuotaBucket).values(**values)
            updates: dict[str, object] = {
                "request_count": LlmQuotaBucket.request_count + 1,
                "reserved_tokens": LlmQuotaBucket.reserved_tokens + reserved_tokens,
            }
            conditions = []
            if request_limit is not None:
                conditions.append(LlmQuotaBucket.request_count < request_limit)
            if token_limit is not None:
                conditions.append(LlmQuotaBucket.reserved_tokens + reserved_tokens <= token_limit)
            upsert = statement.on_conflict_do_update(
                index_elements=["bucket_kind", "bucket_key", "window_start"],
                set_=updates,
                where=and_(*conditions),
            ).returning(LlmQuotaBucket.bucket_kind)
            if await db.scalar(upsert) is None:
                raise PlannerQuotaExceededError("The live planner quota is exhausted")
