"""Session-isolated correction, replan and checkpoint access tests."""

from datetime import UTC, datetime, timedelta
from typing import cast
from uuid import uuid4

import pytest
from langgraph.graph.state import CompiledStateGraph

from app.agent.checkpoints import open_postgres_checkpointer
from app.agent.graph import build_planning_graph
from app.agent.state import AgentState
from app.db.models import Run, RunPlan, UserSession
from app.db.session import database
from app.llm.base import ProviderResult
from app.llm.replay import ReplayPlanner
from app.schemas.planning import NormalizedRequest, OnboardingInput
from app.services.runs import (
    RunStateConflictError,
    RunUnavailableError,
    create_queued_run,
    plan_or_replan_run,
    read_run_checkpoint,
)
from tests.conftest import run_db, test_database_url

PlanningGraph = CompiledStateGraph[AgentState, None, AgentState, AgentState]


class CheckpointAccessProbe:
    """Fail the test if an unauthorized caller reaches checkpoint storage."""

    async def aget_state(self, config: object) -> object:
        raise AssertionError("checkpoint lookup ran before ownership authorization")


def test_replan_versions_and_checkpoint_reads_are_session_scoped() -> None:
    session_id, other_session_id, scope_id = (uuid4() for _ in range(3))
    now = datetime.now(UTC)

    async def no_duplicate(lookup_scope: object, email: str) -> bool:
        assert lookup_scope == scope_id
        return False

    async def planner(request: NormalizedRequest) -> ProviderResult:
        return ReplayPlanner().plan(request, fixture_id="acme_onboarding")

    async def exercise() -> tuple[str, int, int]:
        async with open_postgres_checkpointer(test_database_url) as saver:
            await saver.setup()
            graph = build_planning_graph(
                expected_scope_id=scope_id,
                expected_mode="replay",
                duplicate_email_lookup=no_duplicate,
                planner=planner,
                checkpointer=saver,
            )
            async with database.session_factory() as db:
                db.add_all(
                    [
                        UserSession(
                            id=session_id,
                            token_hash=uuid4().bytes + uuid4().bytes,
                            role="demo",
                            scope_id=scope_id,
                            mode="replay",
                            expires_at=now + timedelta(hours=1),
                        ),
                        UserSession(
                            id=other_session_id,
                            token_hash=uuid4().bytes + uuid4().bytes,
                            role="demo",
                            scope_id=uuid4(),
                            mode="replay",
                            expires_at=now + timedelta(hours=1),
                        ),
                    ]
                )
                await db.commit()
                run = await create_queued_run(db, session_id=session_id)
                actual_run_id = run.id
                try:
                    incomplete = OnboardingInput(
                        contact_email="priya@acme.test",
                        consent_confirmed=True,
                    )
                    first = await plan_or_replan_run(
                        db,
                        session_id=session_id,
                        run_id=actual_run_id,
                        onboarding_input=incomplete,
                        graph=graph,
                    )
                    assert first["status"] == "NEEDS_INPUT"
                    assert first["plan_version"] == 1

                    corrected = OnboardingInput(
                        company_name="Acme Ltd",
                        contact_name="Priya Sharma",
                        contact_email="priya@acme.test",
                        consent_confirmed=True,
                    )
                    second = await plan_or_replan_run(
                        db,
                        session_id=session_id,
                        run_id=actual_run_id,
                        onboarding_input=corrected,
                        graph=graph,
                    )
                    assert second["status"] == "WAITING_APPROVAL"
                    assert second["plan_version"] == 2

                    third = await plan_or_replan_run(
                        db,
                        session_id=session_id,
                        run_id=actual_run_id,
                        onboarding_input=corrected,
                        graph=graph,
                    )
                    assert third["status"] == "WAITING_APPROVAL"
                    assert third["plan_version"] == 3
                    assert third["plan_hash"] != second["plan_hash"]

                    restored = await read_run_checkpoint(
                        db,
                        session_id=session_id,
                        run_id=actual_run_id,
                        graph=graph,
                    )
                    assert restored["plan_version"] == 3
                    assert restored["plan_hash"] == third["plan_hash"]

                    with pytest.raises(RunUnavailableError):
                        await read_run_checkpoint(
                            db,
                            session_id=other_session_id,
                            run_id=actual_run_id,
                            graph=cast(PlanningGraph, CheckpointAccessProbe()),
                        )

                    current_run = await db.get(Run, actual_run_id)
                    assert current_run is not None
                    current_run.status = "REJECTED"
                    await db.commit()
                    with pytest.raises(RunStateConflictError):
                        await plan_or_replan_run(
                            db,
                            session_id=session_id,
                            run_id=actual_run_id,
                            onboarding_input=corrected,
                            graph=graph,
                        )
                    return (
                        restored["status"],
                        first["plan_version"],
                        third["plan_version"],
                    )
                finally:
                    await saver.adelete_thread(str(actual_run_id))
                    await db.execute(
                        RunPlan.__table__.delete().where(RunPlan.run_id == actual_run_id)
                    )
                    await db.delete(run)
                    await db.delete(await db.get(UserSession, session_id))
                    await db.delete(await db.get(UserSession, other_session_id))
                    await db.commit()

    outcome = run_db(exercise())

    assert outcome == ("WAITING_APPROVAL", 1, 3)
