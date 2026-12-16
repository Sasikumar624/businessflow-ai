"""Durable approval interrupt and resume coverage using isolated PostgreSQL."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import func, select

from app.agent.checkpoints import open_postgres_checkpointer
from app.agent.graph import build_planning_graph
from app.db.models import (
    Approval,
    CrmRecord,
    Customer,
    EmailOutbox,
    Run,
    RunPlan,
    ToolReceipt,
    User,
    UserSession,
)
from app.db.session import database
from app.llm.base import ProviderResult
from app.llm.replay import ReplayPlanner
from app.schemas.planning import NormalizedRequest, OnboardingInput
from app.services.runs import create_queued_run, plan_or_replan_run, resume_approved_run
from tests.conftest import run_db, test_database_url


def test_approved_plan_resumes_durable_interrupt_after_checkpointer_reopen() -> None:
    owner_user_id, approver_user_id, owner_session_id, approver_session_id, scope_id = (
        uuid4() for _ in range(5)
    )
    owner_name = f"resume-owner-{owner_user_id.hex[:12]}"
    approver_name = f"resume-approver-{approver_user_id.hex[:12]}"
    now = datetime.now(UTC)
    request = OnboardingInput(
        company_name="Acme Ltd",
        contact_name="Priya Sharma",
        contact_email="priya@acme.test",
        consent_confirmed=True,
    )

    async def no_duplicate(lookup_scope: object, email: str) -> bool:
        assert lookup_scope == scope_id
        assert email == "priya@acme.test"
        return False

    async def planner(normalized: NormalizedRequest) -> ProviderResult:
        return ReplayPlanner().plan(normalized, fixture_id="acme_onboarding")

    async def exercise() -> tuple[str, bool, int]:
        async with database.session_factory() as db:
            db.add_all(
                [
                    User(
                        id=owner_user_id,
                        username=owner_name,
                        role="operator",
                        password_hash="synthetic-test-hash",
                    ),
                    User(
                        id=approver_user_id,
                        username=approver_name,
                        role="approver",
                        password_hash="synthetic-test-hash",
                    ),
                    UserSession(
                        id=owner_session_id,
                        token_hash=uuid4().bytes + uuid4().bytes,
                        user_id=owner_user_id,
                        role="operator",
                        scope_id=scope_id,
                        mode="replay",
                        expires_at=now + timedelta(hours=1),
                    ),
                    UserSession(
                        id=approver_session_id,
                        token_hash=uuid4().bytes + uuid4().bytes,
                        user_id=approver_user_id,
                        role="approver",
                        scope_id=uuid4(),
                        mode="replay",
                        expires_at=now + timedelta(hours=1),
                    ),
                ]
            )
            await db.commit()
            run = await create_queued_run(db, session_id=owner_session_id)
            run_id = run.id
            try:
                async with open_postgres_checkpointer(test_database_url) as saver:
                    await saver.setup()
                    graph = build_planning_graph(
                        expected_scope_id=scope_id,
                        expected_mode="replay",
                        duplicate_email_lookup=no_duplicate,
                        planner=planner,
                        checkpointer=saver,
                    )
                    planned = await plan_or_replan_run(
                        db,
                        session_id=owner_session_id,
                        run_id=run_id,
                        onboarding_input=request,
                        graph=graph,
                    )
                    assert planned["status"] == "WAITING_APPROVAL"
                    assert await graph.aget_state({"configurable": {"thread_id": str(run_id)}})

                plan = await db.scalar(
                    select(RunPlan).where(RunPlan.run_id == run_id, RunPlan.plan_version == 1)
                )
                assert plan is not None
                approval = Approval(
                    run_id=run_id,
                    plan_version=1,
                    plan_hash=plan.plan_hash,
                    decision="APPROVED",
                    actor_session_id=approver_session_id,
                    actor_user_id=approver_user_id,
                    simulated=False,
                    decided_at=now,
                )
                db.add(approval)
                await db.commit()
                await db.refresh(approval)

                async with open_postgres_checkpointer(test_database_url) as saver:
                    graph = build_planning_graph(
                        expected_scope_id=scope_id,
                        expected_mode="replay",
                        duplicate_email_lookup=no_duplicate,
                        planner=planner,
                        checkpointer=saver,
                    )
                    resumed = await resume_approved_run(
                        db,
                        session_id=approver_session_id,
                        user_id=approver_user_id,
                        run_id=run_id,
                        plan_version=1,
                        plan_hash=plan.plan_hash.hex(),
                        graph=graph,
                    )
                    checkpoint = await graph.aget_state(
                        {"configurable": {"thread_id": str(run_id)}}
                    )
                    assert checkpoint.values["approval_id"] == str(approval.id)
                    assert checkpoint.values["approval_committed"] is True
                effect_counts = []
                for model in (Customer, CrmRecord, EmailOutbox, ToolReceipt):
                    count = await db.scalar(
                        select(func.count()).select_from(model).where(model.scope_id == scope_id)
                        if model is not ToolReceipt
                        else select(func.count())
                        .select_from(ToolReceipt)
                        .where(ToolReceipt.run_id == run_id)
                    )
                    effect_counts.append(int(count or 0))
                current = await db.get(Run, run_id)
                return (
                    str(resumed["approval_id"]),
                    bool(resumed.get("approval_committed")),
                    sum(effect_counts) + int(current.status != "WAITING_APPROVAL"),
                )
            finally:
                async with open_postgres_checkpointer(test_database_url) as saver:
                    await saver.adelete_thread(str(run_id))
                await db.execute(Approval.__table__.delete().where(Approval.run_id == run_id))
                await db.execute(RunPlan.__table__.delete().where(RunPlan.run_id == run_id))
                await db.execute(Run.__table__.delete().where(Run.id == run_id))
                await db.execute(
                    UserSession.__table__.delete().where(
                        UserSession.id.in_((owner_session_id, approver_session_id))
                    )
                )
                await db.execute(
                    User.__table__.delete().where(User.id.in_((owner_user_id, approver_user_id)))
                )
                await db.commit()

    approval_id, committed, unexpected_effects = run_db(exercise())
    assert approval_id
    assert committed is True
    assert unexpected_effects == 0
