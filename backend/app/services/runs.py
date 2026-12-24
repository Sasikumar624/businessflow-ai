"""Session-scoped run creation, planning, and checkpoint access operations."""

from datetime import UTC, datetime
from typing import cast
from uuid import UUID

from langgraph.graph.state import CompiledStateGraph
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.checkpoints import (
    checkpoint_config,
    invoke_checkpointed_graph,
    open_postgres_checkpointer,
    resume_checkpointed_graph,
)
from app.agent.graph import build_planning_graph, canonical_plan_hash
from app.agent.state import AgentState
from app.db.models import Approval, Run, RunPlan, User, UserSession
from app.llm.base import ProviderResult
from app.llm.errors import PlannerSemanticError
from app.llm.replay import ReplayPlanner
from app.schemas.planning import NormalizedRequest, OnboardingInput, ProposedPlan
from app.services.ownership import duplicate_customer, owned_run, record_owner
from app.services.planning import plan_live, plan_replay
from app.services.policy import validate_plan_semantics


class SessionUnavailableError(Exception):
    """The trusted server-side session scope is missing, expired, or revoked."""


class RunUnavailableError(Exception):
    """A run or its checkpoint is unavailable in the caller's session scope."""


class RunStateConflictError(Exception):
    """The run cannot be planned or replanned from its current lifecycle state."""


async def create_queued_run(session: AsyncSession, *, session_id: UUID) -> Run:
    """Create a queued run only under an active, server-authenticated session."""
    owner = await session.scalar(
        select(UserSession).where(
            UserSession.id == session_id,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > datetime.now(UTC),
        )
    )
    if owner is None:
        raise SessionUnavailableError("The session is unavailable")

    run = Run(session_id=owner.id, mode=owner.mode)
    session.add(run)
    await session.commit()
    await session.refresh(run)
    return run


async def create_fixture_replay_run(
    session: AsyncSession,
    *,
    session_id: UUID,
    scope_id: UUID,
    fixture_id: str,
    consent_confirmed: bool,
    database_url: str,
) -> tuple[Run, AgentState]:
    """Create and plan one known fixture for an active replay session after consent."""
    owner = await active_owner_session(session, session_id=session_id)
    if (
        owner is None
        or owner.role not in {"operator", "demo"}
        or owner.mode != "replay"
        or owner.scope_id != scope_id
        or not consent_confirmed
    ):
        raise RunUnavailableError("The run is unavailable")

    replay_planner = ReplayPlanner()
    fixture_request = replay_planner.request_for_fixture(fixture_id=fixture_id)
    onboarding_input = OnboardingInput.model_validate(fixture_request.model_dump(mode="json"))

    async def duplicate_lookup(lookup_scope_id: UUID, email: str) -> bool:
        return await duplicate_customer(session, lookup_scope_id, email)

    async def planner(normalized: NormalizedRequest) -> ProviderResult:
        return plan_replay(normalized, fixture_id=fixture_id)

    async with open_postgres_checkpointer(database_url) as checkpointer:
        # Fail before creating a run if the one-time checkpoint setup was not completed.
        await checkpointer.aget_tuple(checkpoint_config(UUID(int=0)))
        graph = build_planning_graph(
            expected_scope_id=owner.scope_id,
            expected_mode="replay",
            duplicate_email_lookup=duplicate_lookup,
            planner=planner,
            checkpointer=checkpointer,
        )
        run = await create_queued_run(session, session_id=owner.id)
        result = await plan_or_replan_run(
            session,
            session_id=owner.id,
            run_id=run.id,
            onboarding_input=onboarding_input,
            graph=graph,
        )
    return run, result


async def replan_fixture_run(
    session: AsyncSession,
    *,
    session_id: UUID,
    scope_id: UUID,
    run_id: UUID,
    fixture_id: str,
    consent_confirmed: bool,
    database_url: str,
) -> AgentState:
    """Replace a pending replay run with a newly selected packaged fixture."""
    owner = await active_owner_session(session, session_id=session_id)
    if (
        owner is None
        or owner.role not in {"operator", "demo"}
        or owner.mode != "replay"
        or owner.scope_id != scope_id
        or not consent_confirmed
    ):
        raise RunUnavailableError("The run is unavailable")

    current_session_id = owner.id
    existing_run = await owned_run(session, owner.id, run_id)
    if existing_run is None:
        raise RunUnavailableError("The run is unavailable")
    owner = await record_owner(session, existing_run.session_id)
    if owner is None:
        raise RunUnavailableError("The run is unavailable")

    replay_planner = ReplayPlanner()
    fixture_request = replay_planner.request_for_fixture(fixture_id=fixture_id)
    onboarding_input = OnboardingInput.model_validate(fixture_request.model_dump(mode="json"))

    async def duplicate_lookup(lookup_scope_id: UUID, email: str) -> bool:
        return await duplicate_customer(session, lookup_scope_id, email)

    async def planner(normalized: NormalizedRequest) -> ProviderResult:
        return plan_replay(normalized, fixture_id=fixture_id)

    async with open_postgres_checkpointer(database_url) as checkpointer:
        await checkpointer.aget_tuple(checkpoint_config(UUID(int=0)))
        graph = build_planning_graph(
            expected_scope_id=owner.scope_id,
            expected_mode="replay",
            duplicate_email_lookup=duplicate_lookup,
            planner=planner,
            checkpointer=checkpointer,
        )
        return await plan_or_replan_run(
            session,
            session_id=current_session_id,
            run_id=run_id,
            onboarding_input=onboarding_input,
            graph=graph,
        )


async def plan_private_intake(
    session: AsyncSession,
    *,
    session_id: UUID,
    scope_id: UUID,
    onboarding_input: OnboardingInput | NormalizedRequest,
    database_url: str,
    run_id: UUID | None = None,
    expected_version: int | None = None,
) -> tuple[Run, AgentState]:
    """Plan private synthetic intake without approval or business effects."""
    owner = await active_owner_session(session, session_id=session_id)
    if (
        owner is None
        or owner.role != "operator"
        or owner.mode != "live"
        or owner.scope_id != scope_id
    ):
        raise RunUnavailableError("The private operator session is unavailable")

    current_session_id = owner.id
    if run_id is not None:
        existing_run = await owned_run(session, current_session_id, run_id)
        if existing_run is None:
            raise RunUnavailableError("The run is unavailable")
        owner = await record_owner(session, existing_run.session_id)
        if owner is None:
            raise RunUnavailableError("The run is unavailable")

    async def duplicate_lookup(lookup_scope_id: UUID, email: str) -> bool:
        return await duplicate_customer(session, lookup_scope_id, email)

    async def planner(normalized: NormalizedRequest) -> ProviderResult:
        if not normalized.contact_email.endswith(".test"):
            raise PlannerSemanticError("Synthetic customer emails must end in .test")
        return await plan_live(normalized, session_id=current_session_id, db=session)

    async with open_postgres_checkpointer(database_url) as checkpointer:
        await checkpointer.aget_tuple(checkpoint_config(UUID(int=0)))
        graph = build_planning_graph(
            expected_scope_id=owner.scope_id,
            expected_mode="live",
            duplicate_email_lookup=duplicate_lookup,
            planner=planner,
            checkpointer=checkpointer,
        )
        run = (
            await create_queued_run(session, session_id=owner.id)
            if run_id is None
            else await read_scoped_run(session, session_id=current_session_id, run_id=run_id)
        )
        if run is None or run.mode != "live":
            raise RunUnavailableError("The run is unavailable")
        result = await plan_or_replan_run(
            session,
            session_id=current_session_id,
            run_id=run.id,
            onboarding_input=onboarding_input,
            graph=graph,
            expected_version=expected_version,
        )
        return run, result


async def read_scoped_run(session: AsyncSession, *, session_id: UUID, run_id: UUID) -> Run | None:
    """Read a run only when its owning server session matches the trusted scope."""
    return await owned_run(session, session_id, run_id)


PlanningGraph = CompiledStateGraph[AgentState, None, AgentState, AgentState]
PLANNABLE_RUN_STATES = {"QUEUED", "NEEDS_INPUT", "WAITING_APPROVAL", "FAILED"}
REPLANNABLE_FAILURE_STAGES = {None, "prepare", "plan", "validate"}


async def plan_or_replan_run(
    session: AsyncSession,
    *,
    session_id: UUID,
    run_id: UUID,
    onboarding_input: OnboardingInput | NormalizedRequest,
    graph: PlanningGraph,
    expected_version: int | None = None,
) -> AgentState:
    """Authorize and lock a pre-execution run, create a new version, then plan it.

    The lock is released before graph execution so no DB transaction spans a model
    request. The run stays in PLANNING until the graph result is committed.
    """
    owner = await active_owner_session(session, session_id=session_id)
    if owner is None:
        raise RunUnavailableError("The run is unavailable")
    current_mode = owner.mode
    accessible = await owned_run(session, owner.id, run_id)
    run = (
        await session.scalar(
            select(Run)
            .where(Run.id == accessible.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if accessible
        else None
    )
    if run is not None:
        owner = await record_owner(session, run.session_id)
    if owner is None:
        raise RunUnavailableError("The run is unavailable")
    if run is None:
        raise RunUnavailableError("The run is unavailable")
    if expected_version is not None and (run.current_plan_version or 0) != expected_version:
        raise RunStateConflictError("The request version changed before correction")
    if run.mode != current_mode:
        raise RunStateConflictError("Sign in with the request mode before replanning")
    if run.current_plan_version is not None:
        prior_plan = await session.scalar(
            select(RunPlan).where(
                RunPlan.run_id == run.id, RunPlan.plan_version == run.current_plan_version
            )
        )
        prior_is_change = (
            prior_plan is not None and prior_plan.normalized_request.get("change") is not None
        )
        next_is_change = (
            isinstance(onboarding_input, NormalizedRequest) and onboarding_input.change is not None
        )
        if prior_plan is not None and prior_is_change != next_is_change:
            raise RunStateConflictError(
                "A request cannot change between onboarding and customer updates"
            )
    if run.status not in PLANNABLE_RUN_STATES or (
        run.status == "FAILED" and run.failure_stage not in REPLANNABLE_FAILURE_STAGES
    ):
        raise RunStateConflictError("The run cannot be replanned from its current state")

    next_version = (run.current_plan_version or 0) + 1
    run.status = "PLANNING"
    run.current_plan_version = next_version
    run.failure_stage = None
    run.failure_code = None
    await session.commit()

    initial_state: AgentState = {
        "run_id": str(run.id),
        "session_id": str(owner.id),
        "scope_id": str(owner.scope_id),
        "status": "PLANNING",
        "onboarding_input": onboarding_input.model_dump(mode="json"),
        "plan_version": next_version,
        "normalized_request": None,
        "plan": None,
        "plan_hash": None,
        "missing_fields": [],
        "clarification_code": None,
        "mode": None,
        "model": None,
        "prompt_version": None,
        "fixture_id": None,
        "failure_stage": None,
        "failure_code": None,
    }
    result = await invoke_checkpointed_graph(graph, initial_state)

    current_run = await session.scalar(
        select(Run)
        .where(Run.id == run_id, Run.session_id == owner.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if (
        current_run is None
        or current_run.current_plan_version != next_version
        or current_run.status != "PLANNING"
    ):
        await session.rollback()
        raise RunStateConflictError("The run changed while planning was in progress")
    current_run.status = result["status"]
    current_run.failure_stage = result.get("failure_stage")
    current_run.failure_code = result.get("failure_code")
    if result["status"] == "WAITING_APPROVAL":
        normalized = result.get("normalized_request")
        plan = result.get("plan")
        plan_hash = result.get("plan_hash")
        if (
            not isinstance(normalized, dict)
            or not isinstance(plan, dict)
            or not isinstance(plan_hash, str)
        ):
            current_run.status = "FAILED"
            current_run.failure_stage = "persist_plan"
            current_run.failure_code = "plan_state_invalid"
            await session.commit()
            raise RunStateConflictError("The planned run could not be persisted")
        expected_hash = canonical_plan_hash(
            run_id=str(current_run.id),
            plan_version=next_version,
            normalized_request=normalized,
            plan=plan,
        )
        if expected_hash != plan_hash:
            current_run.status = "FAILED"
            current_run.failure_stage = "persist_plan"
            current_run.failure_code = "plan_digest_mismatch"
            await session.commit()
            raise RunStateConflictError("The planned run could not be persisted")
        session.add(
            RunPlan(
                run_id=current_run.id,
                plan_version=next_version,
                normalized_request=normalized,
                plan_json=plan,
                plan_hash=bytes.fromhex(plan_hash),
                mode=current_run.mode,
                model=result.get("model"),
                prompt_version=result.get("prompt_version"),
            )
        )
    await session.commit()
    return result


async def read_run_checkpoint(
    session: AsyncSession,
    *,
    session_id: UUID,
    run_id: UUID,
    graph: PlanningGraph,
) -> AgentState:
    """Authorize run and active session ownership before querying its checkpoint."""
    owner = await active_owner_session(session, session_id=session_id)
    if owner is None:
        raise RunUnavailableError("The run is unavailable")
    run = await owned_run(session, owner.id, run_id)
    if run is not None:
        owner = await record_owner(session, run.session_id)
    if owner is None:
        raise RunUnavailableError("The run is unavailable")
    if run is None:
        raise RunUnavailableError("The run is unavailable")

    snapshot = await graph.aget_state(checkpoint_config(run_id))
    state = snapshot.values
    if (
        not state
        or state.get("run_id") != str(run.id)
        or state.get("session_id") != str(owner.id)
        or state.get("scope_id") != str(owner.scope_id)
        or state.get("plan_version") != run.current_plan_version
    ):
        raise RunUnavailableError("The run is unavailable")
    return cast(AgentState, state)


async def resume_approved_run(
    session: AsyncSession,
    *,
    session_id: UUID,
    user_id: UUID,
    run_id: UUID,
    plan_version: int,
    plan_hash: str,
    graph: PlanningGraph,
) -> AgentState:
    """Revalidate a committed private approval, commit reads, then resume its interrupt.

    The approval reference is constructed from locked database rows. No caller-supplied
    approval identifier or decision is passed into the graph.
    """
    approver = await active_owner_session(session, session_id=session_id)
    if approver is None or approver.role != "approver" or approver.user_id != user_id:
        raise RunUnavailableError("The run is unavailable")
    run = await session.scalar(
        select(Run)
        .where(Run.id == run_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if run is None:
        raise RunUnavailableError("The run is unavailable")
    owner = await record_owner(session, run.session_id)
    if owner is None or owner.role != "operator" or owner.user_id == user_id:
        raise RunUnavailableError("The run is unavailable")
    if run.status != "WAITING_APPROVAL" or run.current_plan_version != plan_version:
        raise RunStateConflictError("The approved plan is no longer current")

    plan = await session.scalar(
        select(RunPlan)
        .where(RunPlan.run_id == run.id, RunPlan.plan_version == plan_version)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    approval = await session.scalar(
        select(Approval)
        .where(
            Approval.run_id == run.id,
            Approval.plan_version == plan_version,
            Approval.decision == "APPROVED",
            Approval.simulated.is_(False),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if plan is None or approval is None or plan.plan_hash.hex() != plan_hash:
        raise RunStateConflictError("The approved plan is unavailable")
    if (
        approval.plan_hash != plan.plan_hash
        or approval.actor_user_id != user_id
        or not await _active_approver(session, approval)
    ):
        raise RunUnavailableError("The run is unavailable")
    try:
        normalized = NormalizedRequest.model_validate(plan.normalized_request)
        proposed = ProposedPlan.model_validate(plan.plan_json)
        validate_plan_semantics(normalized, proposed)
    except (ValueError, PlannerSemanticError) as error:
        raise RunStateConflictError("The approved plan failed validation") from error
    expected_hash = canonical_plan_hash(
        run_id=str(run.id),
        plan_version=plan_version,
        normalized_request=normalized.model_dump(mode="json"),
        plan=proposed.model_dump(mode="json"),
    )
    if (
        normalized.consent_confirmed is not True
        or plan.mode != run.mode
        or expected_hash != plan_hash
    ):
        raise RunStateConflictError("The approved plan failed validation")

    checkpoint = await graph.aget_state(checkpoint_config(run.id))
    if (
        not checkpoint.values
        or checkpoint.values.get("run_id") != str(run.id)
        or checkpoint.values.get("plan_version") != plan_version
        or checkpoint.values.get("plan_hash") != plan_hash
        or "approval" not in checkpoint.next
        or not checkpoint.tasks
        or not checkpoint.tasks[0].interrupts
    ):
        raise RunStateConflictError("The approval interrupt is unavailable")

    reference: dict[str, object] = {
        "run_id": str(run.id),
        "plan_version": plan_version,
        "plan_hash": plan_hash,
        "approval_id": str(approval.id),
        "decision": "APPROVED",
    }
    await session.commit()
    result = await resume_checkpointed_graph(
        graph,
        run_id=run.id,
        approval_reference=reference,
    )
    if (
        result.get("approval_id") != str(approval.id)
        or result.get("approval_committed") is not True
        or result.get("plan_hash") != plan_hash
        or result.get("plan_version") != plan_version
    ):
        raise RunStateConflictError("The approval interrupt did not accept the reference")
    return result


async def _active_approver(session: AsyncSession, approval: Approval) -> bool:
    """Require the original private approval session and active principal."""
    if approval.actor_user_id is None:
        return False
    actor = await session.scalar(
        select(UserSession)
        .join(User, User.id == UserSession.user_id)
        .where(
            UserSession.id == approval.actor_session_id,
            UserSession.user_id == approval.actor_user_id,
            UserSession.role == "approver",
            User.role == "approver",
            User.is_active.is_(True),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return actor is not None


async def active_owner_session(
    session: AsyncSession,
    *,
    session_id: UUID,
) -> UserSession | None:
    """Resolve an active demo or private session with a still-active principal."""
    return await session.scalar(
        select(UserSession)
        .outerjoin(User, User.id == UserSession.user_id)
        .where(
            UserSession.id == session_id,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > datetime.now(UTC),
            or_(
                and_(
                    UserSession.role == "demo",
                    UserSession.user_id.is_(None),
                    UserSession.mode == "replay",
                ),
                and_(
                    UserSession.role.in_(("operator", "approver")),
                    UserSession.user_id.is_not(None),
                    User.role == UserSession.role,
                    User.is_active.is_(True),
                ),
            ),
        )
    )
