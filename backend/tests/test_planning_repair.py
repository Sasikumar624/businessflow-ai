"""Bounded live-provider repair and usage evidence using only a fake provider."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from pydantic import SecretStr
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.models import LlmQuotaBucket, LlmUsage, User, UserSession
from app.db.session import database
from app.llm.base import ProviderResult
from app.llm.replay import ReplayPlanner
from app.schemas.planning import NormalizedRequest
from app.services.llm_quota import reserve_live_attempt
from app.services.planning import plan_live
from tests.conftest import run_db


class RepairingProvider:
    def __init__(self, valid_result: ProviderResult) -> None:
        self._valid_result = valid_result
        self.feedback: list[str | None] = []

    async def plan(
        self, request: NormalizedRequest, *, repair_feedback: str | None = None
    ) -> ProviderResult:
        self.feedback.append(repair_feedback)
        if len(self.feedback) == 1:
            wrong_arguments = self._valid_result.plan.steps[0].arguments.model_copy(
                update={"contact_email": "other@acme.test"}
            )
            invalid_plan = self._valid_result.plan.model_copy(
                update={
                    "steps": [
                        self._valid_result.plan.steps[0].model_copy(
                            update={"arguments": wrong_arguments}
                        ),
                        *self._valid_result.plan.steps[1:],
                    ]
                }
            )
            return replace(self._valid_result, plan=invalid_plan)
        return self._valid_result


@pytest.mark.usefixtures("preserve_global_quota")
def test_live_planning_repairs_once_and_records_each_attempt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, user_id = uuid4(), uuid4()
    quota_start = datetime(2600, 1, 1, tzinfo=UTC) + timedelta(days=session_id.int % 100_000)

    async def reserve_synthetic_attempt(
        db: AsyncSession, *, session_id: UUID, reserved_tokens: int = 2048
    ) -> None:
        assert reserved_tokens == 2048
        await reserve_live_attempt(
            db, session_id=session_id, now=quota_start, reserved_tokens=reserved_tokens
        )

    monkeypatch.setattr("app.services.planning.reserve_live_attempt", reserve_synthetic_attempt)
    request = NormalizedRequest(
        company_name="Acme Ltd",
        contact_name="Priya Sharma",
        contact_email="priya@acme.test",
        consent_confirmed=True,
        requested_actions=["create_customer", "upsert_crm", "draft_welcome_email"],
    )
    recorded = ReplayPlanner().plan(request, fixture_id="acme_onboarding")
    provider = RepairingProvider(replace(recorded, mode="live", fixture_id=None))
    settings = Settings(
        _env_file=None,
        llm_mode="live",
        llm_live_enabled=True,
        groq_api_key=SecretStr("synthetic-test-key"),
    )
    monkeypatch.setattr("app.services.planning.get_settings", lambda: settings)

    async def seed() -> None:
        async with database.session_factory() as db:
            db.add(
                User(
                    id=user_id,
                    username=f"planner-{user_id.hex[:12]}",
                    role="operator",
                    password_hash="synthetic-test-hash",
                )
            )
            db.add(
                UserSession(
                    id=session_id,
                    token_hash=uuid4().bytes + uuid4().bytes,
                    user_id=user_id,
                    role="operator",
                    scope_id=uuid4(),
                    mode="live",
                    expires_at=datetime.now(UTC) + timedelta(hours=1),
                )
            )
            await db.commit()

    run_db(seed())

    async def run_plan() -> ProviderResult:
        async with database.session_factory() as db:
            return await plan_live(request, session_id=session_id, db=db, provider=provider)

    result = run_db(run_plan())

    async def inspect_and_clean() -> list[str]:
        async with database.session_factory() as db:
            statuses = list(
                await db.scalars(
                    select(LlmUsage.status)
                    .where(LlmUsage.session_id == session_id)
                    .order_by(LlmUsage.created_at, LlmUsage.id)
                )
            )
            await db.execute(delete(LlmUsage).where(LlmUsage.session_id == session_id))
            await db.execute(
                delete(LlmQuotaBucket).where(
                    LlmQuotaBucket.bucket_key.in_([str(session_id), "all"])
                    & (LlmQuotaBucket.window_start == quota_start)
                )
            )
            await db.execute(delete(UserSession).where(UserSession.id == session_id))
            await db.execute(delete(User).where(User.id == user_id))
            await db.commit()
            return statuses

    statuses = run_db(inspect_and_clean())
    assert result.mode == "live"
    assert provider.feedback == [None, "planner_semantic_invalid"]
    assert statuses == ["FAILED", "SUCCEEDED"]
