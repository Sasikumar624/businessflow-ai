"""Run plan preview and version-bound human approval decisions."""

import hmac
from datetime import UTC, datetime
from typing import Annotated, Literal, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.checkpoints import open_postgres_checkpointer
from app.agent.graph import build_planning_graph, canonical_plan_hash
from app.agent.state import AgentRunStatus
from app.api.dependencies import AuthContext, get_auth_context, require_csrf
from app.api.schemas.approvals import (
    ApprovalDecisionRequest,
    ApprovalDecisionResponse,
    ApprovalResumeResponse,
    PlanPreview,
)
from app.api.schemas.reports import (
    AuditEventResponse,
    EffectCounts,
    RunReport,
    StepProgressReport,
)
from app.api.schemas.runs import (
    LiveRunRequest,
    LiveRunResponse,
    ReplayRunCreateRequest,
    ReplayRunCreateResponse,
    ReplayRunReplanRequest,
    ReplayRunReplanResponse,
    RunListItem,
    RunListResponse,
)
from app.core.config import get_settings
from app.core.errors import ApiError
from app.core.rate_limit import WindowRateLimiter
from app.db.models import Approval, AuditEvent, Customer, Run, RunPlan, UserSession
from app.db.session import get_db_session
from app.llm.base import ProviderResult
from app.llm.errors import PlannerError, PlannerSemanticError, ReplayFixtureError
from app.schemas.planning import NormalizedRequest, ProposedPlan
from app.services.execution import ExecutionConflictError, execute_approved_run
from app.services.ownership import record_owner
from app.services.policy import validate_plan_semantics
from app.services.runs import (
    RunStateConflictError,
    RunUnavailableError,
    SessionUnavailableError,
    create_fixture_replay_run,
    plan_private_intake,
    replan_fixture_run,
    resume_approved_run,
)
from app.services.verification import verify_and_report_run

router = APIRouter(prefix="/api/v1/runs", tags=["runs"])
DbSession = Annotated[AsyncSession, Depends(get_db_session)]
CurrentAuth = Annotated[AuthContext, Depends(get_auth_context)]
DEMO_RUN_LIMITER = WindowRateLimiter(limit=10, window_seconds=60 * 60)


@router.get("", response_model=RunListResponse)
async def list_runs(
    auth: CurrentAuth,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=50)] = 25,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
) -> RunListResponse:
    """List a bounded set of runs owned by this session or awaiting this approver."""
    query = select(Run)
    if auth.role == "approver":
        query = query.join(UserSession, UserSession.id == Run.session_id).where(
            UserSession.role == "operator",
            UserSession.user_id.is_not(None),
        )
    elif auth.role == "operator":
        query = query.join(UserSession, UserSession.id == Run.session_id).where(
            UserSession.user_id == auth.session.user_id, UserSession.role == "operator"
        )
    else:
        query = query.where(Run.session_id == auth.session.id)
    runs = await db.scalars(
        query.order_by(Run.created_at.desc(), Run.id.desc()).offset(offset).limit(limit)
    )
    return RunListResponse(
        items=[
            RunListItem(
                run_id=run.id,
                status=cast(AgentRunStatus, run.status),
                mode=cast(Literal["live", "replay", "local"], run.mode),
                created_at=run.created_at,
                plan_version=run.current_plan_version,
                failure_code=run.failure_code,
            )
            for run in runs
        ],
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=ReplayRunCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_replay_run(
    payload: ReplayRunCreateRequest,
    request: Request,
    auth: CurrentAuth,
    db: DbSession,
) -> ReplayRunCreateResponse:
    """Create and plan one packaged synthetic fixture after explicit consent."""
    require_csrf(request, auth)
    if auth.role not in {"operator", "demo"}:
        raise ApiError(403, "run_creation_forbidden", "This session cannot create replay runs.")
    if auth.session.mode != "replay" or (auth.role == "operator" and auth.user is None):
        raise ApiError(
            403, "replay_session_required", "This endpoint accepts replay sessions only."
        )
    if auth.is_demo and not DEMO_RUN_LIMITER.allow(str(auth.session.id)):
        raise ApiError(429, "demo_run_rate_limited", "Too many replay runs. Try again later.")

    settings = get_settings()
    if not settings.database_url:
        raise ApiError(503, "database_unavailable", "Run storage is unavailable.")

    try:
        run, result = await create_fixture_replay_run(
            db,
            session_id=auth.session.id,
            scope_id=auth.session.scope_id,
            fixture_id=payload.fixture_id,
            consent_confirmed=payload.consent_confirmed,
            database_url=settings.database_url,
        )
    except ReplayFixtureError as error:
        raise ApiError(
            503, "replay_fixture_unavailable", "The selected replay fixture is unavailable."
        ) from error
    except SessionUnavailableError as error:
        raise ApiError(
            401, "authentication_required", "The operator session is unavailable."
        ) from error
    except RunUnavailableError as error:
        raise ApiError(404, "run_unavailable", "The run is unavailable.") from error
    except RunStateConflictError as error:
        raise ApiError(409, "run_planning_conflict", str(error)) from error

    return ReplayRunCreateResponse(
        run_id=run.id,
        status=result["status"],
        mode="replay",
        fixture_id=payload.fixture_id,
        plan_version=result.get("plan_version"),
        failure_code=result.get("failure_code"),
    )


async def _private_intake_response(
    payload: LiveRunRequest,
    request: Request,
    auth: CurrentAuth,
    db: DbSession,
    run_id: UUID | None = None,
) -> LiveRunResponse:
    require_csrf(request, auth)
    settings = get_settings()
    if (
        auth.role != "operator"
        or auth.user is None
        or auth.session.mode != "live"
        or settings.llm_mode != "live"
        or not settings.llm_live_enabled
        or not settings.groq_api_key
    ):
        raise ApiError(
            403,
            "private_live_required",
            "Custom intake requires an enabled private live operator session.",
        )
    if not settings.database_url:
        raise ApiError(503, "database_unavailable", "Run storage is unavailable.")
    from app.schemas.planning import OnboardingInput

    try:
        run, result = await plan_private_intake(
            db,
            session_id=auth.session.id,
            scope_id=auth.session.scope_id,
            onboarding_input=OnboardingInput.model_validate(
                payload.model_dump(exclude={"synthetic_confirmed"})
            ),
            database_url=settings.database_url,
            run_id=run_id,
        )
    except (RunUnavailableError, SessionUnavailableError) as error:
        raise ApiError(404, "run_unavailable", "The run is unavailable.") from error
    except RunStateConflictError as error:
        raise ApiError(409, "run_planning_conflict", str(error)) from error
    return LiveRunResponse(
        run_id=run.id,
        status=result["status"],
        plan_version=result.get("plan_version"),
        failure_code=result.get("failure_code"),
        missing_fields=result.get("missing_fields", []),
    )


@router.post("/live", response_model=LiveRunResponse, status_code=201)
async def create_private_run(
    payload: LiveRunRequest,
    request: Request,
    auth: CurrentAuth,
    db: DbSession,
) -> LiveRunResponse:
    return await _private_intake_response(payload, request, auth, db)


@router.post("/{run_id}/live-replan", response_model=LiveRunResponse)
async def replan_private_run(
    run_id: UUID,
    payload: LiveRunRequest,
    request: Request,
    auth: CurrentAuth,
    db: DbSession,
) -> LiveRunResponse:
    return await _private_intake_response(payload, request, auth, db, run_id)


@router.post("/{run_id}/replan", response_model=ReplayRunReplanResponse)
async def replan_replay_run(
    run_id: UUID,
    payload: ReplayRunReplanRequest,
    request: Request,
    auth: CurrentAuth,
    db: DbSession,
) -> ReplayRunReplanResponse:
    """Replace a pending replay plan with one of the explicitly selected fixtures."""
    require_csrf(request, auth)
    if auth.role not in {"operator", "demo"} or auth.session.mode != "replay":
        raise ApiError(403, "replay_session_required", "A replay owner session is required.")
    if auth.is_demo and not DEMO_RUN_LIMITER.allow(str(auth.session.id)):
        raise ApiError(429, "demo_run_rate_limited", "Too many replay actions. Try again later.")

    settings = get_settings()
    if not settings.database_url:
        raise ApiError(503, "database_unavailable", "Run storage is unavailable.")
    try:
        result = await replan_fixture_run(
            db,
            session_id=auth.session.id,
            scope_id=auth.session.scope_id,
            run_id=run_id,
            fixture_id=payload.fixture_id,
            consent_confirmed=payload.consent_confirmed,
            database_url=settings.database_url,
        )
    except ReplayFixtureError as error:
        raise ApiError(
            422, "replay_fixture_invalid", "Select one of the available synthetic examples."
        ) from error
    except RunUnavailableError as error:
        raise ApiError(404, "run_unavailable", "The run is unavailable.") from error
    except RunStateConflictError as error:
        raise ApiError(409, "run_replan_conflict", str(error)) from error

    return ReplayRunReplanResponse(
        run_id=run_id,
        status=result["status"],
        mode="replay",
        fixture_id=payload.fixture_id,
        plan_version=result.get("plan_version"),
        failure_code=result.get("failure_code"),
    )


@router.get("/{run_id}/report", response_model=RunReport)
async def run_report(run_id: UUID, auth: CurrentAuth, db: DbSession) -> RunReport:
    """Return only persisted sandbox effects and complete an executing run after verification."""
    run = await _accessible_run(db, run_id=run_id, auth=auth)
    if (
        run.current_plan_version is None
        or run.status in {"QUEUED", "PLANNING", "NEEDS_INPUT"}
        or (
            run.status == "FAILED"
            and run.failure_stage in {"prepare", "plan", "validate", "persist_plan"}
        )
    ):
        return RunReport(
            run_id=run.id,
            status=cast(
                Literal[
                    "QUEUED",
                    "PLANNING",
                    "NEEDS_INPUT",
                    "WAITING_APPROVAL",
                    "EXECUTING",
                    "COMPLETED",
                    "REJECTED",
                    "FAILED",
                ],
                run.status,
            ),
            mode=cast(Literal["live", "replay"], run.mode),
            verification_passed=False,
            effects=EffectCounts(
                customers_created=0,
                crm_records_written=0,
                email_drafts_created=0,
                emails_sent=0,
            ),
            receipt_count=0,
            attempt_count=0,
            failure_code=run.failure_code,
            resume_eligible=False,
        )
    data = await verify_and_report_run(
        db, run_id=run.id, actor_session_id=auth.session.id, finalize=False
    )
    return RunReport(
        run_id=data.run_id,
        status=cast(
            Literal[
                "QUEUED",
                "PLANNING",
                "NEEDS_INPUT",
                "WAITING_APPROVAL",
                "EXECUTING",
                "COMPLETED",
                "REJECTED",
                "FAILED",
            ],
            data.status,
        ),
        mode=cast(Literal["live", "replay"], data.mode),
        verification_passed=data.verification_passed,
        effects=EffectCounts(
            customers_created=data.customers_created,
            crm_records_written=data.crm_records_written,
            email_drafts_created=data.email_drafts_created,
        ),
        receipt_count=data.receipt_count,
        attempt_count=data.attempt_count,
        failure_code=data.failure_code,
        plan_version=data.plan_version,
        plan_hash=data.plan_hash,
        resume_eligible=run.status == "EXECUTING"
        or (run.status == "FAILED" and run.failure_stage == "execute"),
        steps=[StepProgressReport.model_validate(step) for step in data.steps],
    )


@router.get("/{run_id}/audit", response_model=list[AuditEventResponse])
async def run_audit(
    run_id: UUID,
    auth: CurrentAuth,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[AuditEventResponse]:
    """Return a bounded, scoped audit history without request text or credentials."""
    await _accessible_run(db, run_id=run_id, auth=auth)
    events = await db.scalars(
        select(AuditEvent)
        .where(AuditEvent.run_id == run_id)
        .order_by(AuditEvent.created_at.desc())
        .limit(limit)
    )
    return [
        AuditEventResponse(
            id=event.id,
            event_type=event.event_type,
            metadata=event.metadata_json,
            created_at=event.created_at,
        )
        for event in events
    ]


@router.get("/{run_id}/plan", response_model=PlanPreview)
async def preview_plan(run_id: UUID, auth: CurrentAuth, db: DbSession) -> PlanPreview:
    """Return the persisted exact plan only to its owner or an authorized approver."""
    run = await _accessible_run(db, run_id=run_id, auth=auth)
    if (
        run.status not in {"WAITING_APPROVAL", "EXECUTING", "FAILED", "COMPLETED", "REJECTED"}
        or run.current_plan_version is None
    ):
        raise ApiError(409, "run_plan_unavailable", "The run has no available plan.")
    plan = await _current_plan(db, run)
    _validate_stored_plan(run, plan)
    return PlanPreview(
        run_id=run.id,
        owner_session_active=await record_owner(db, run.session_id) is not None,
        plan_version=plan.plan_version,
        plan_hash=plan.plan_hash.hex(),
        normalized_request=plan.normalized_request,
        plan=ProposedPlan.model_validate(plan.plan_json),
        mode=plan.mode,  # type: ignore[arg-type]
        model=plan.model,
        prompt_version=plan.prompt_version,
    )


@router.post("/{run_id}/approve", response_model=ApprovalDecisionResponse)
async def approve_run(
    run_id: UUID,
    payload: ApprovalDecisionRequest,
    request: Request,
    auth: CurrentAuth,
    db: DbSession,
) -> ApprovalDecisionResponse:
    """Persist a private approver's exact-plan decision; execution is a later ticket."""
    return await _decide(run_id, payload, request, auth, db, "APPROVED")


@router.post("/{run_id}/reject", response_model=ApprovalDecisionResponse)
async def reject_run(
    run_id: UUID,
    payload: ApprovalDecisionRequest,
    request: Request,
    auth: CurrentAuth,
    db: DbSession,
) -> ApprovalDecisionResponse:
    """Persist a private approver's rejection without performing business writes."""
    return await _decide(run_id, payload, request, auth, db, "REJECTED")


@router.post("/{run_id}/resume", response_model=ApprovalResumeResponse)
async def resume_run(
    run_id: UUID,
    payload: ApprovalDecisionRequest,
    request: Request,
    auth: CurrentAuth,
    db: DbSession,
) -> ApprovalResumeResponse:
    """Resume the durable approval interrupt using only a committed DB decision."""
    require_csrf(request, auth)
    if auth.role != "approver" or auth.is_demo or auth.user is None:
        raise ApiError(403, "approver_required", "An authorized private approver is required.")
    run = await db.scalar(select(Run).where(Run.id == run_id))
    if run is None:
        raise ApiError(404, "run_unavailable", "The run is unavailable.")
    owner = await db.scalar(select(UserSession).where(UserSession.id == run.session_id))
    if owner is None:
        raise ApiError(404, "run_unavailable", "The run is unavailable.")
    settings = get_settings()
    approval_id: UUID
    try:
        if run.status == "EXECUTING" or (run.status == "FAILED" and run.failure_stage == "execute"):
            approval = await db.scalar(
                select(Approval).where(
                    Approval.run_id == run.id,
                    Approval.plan_version == payload.plan_version,
                    Approval.decision == "APPROVED",
                    Approval.simulated.is_(False),
                )
            )
            if approval is None:
                raise ExecutionConflictError("The committed approval is unavailable")
            approval_id = approval.id
            execution = await execute_approved_run(
                db,
                run_id=run.id,
                operator_session_id=owner.id,
                approver_session_id=auth.session.id,
                approver_user_id=auth.user.id,
                plan_version=payload.plan_version,
                plan_hash=payload.plan_hash,
                recovery=True,
            )
        else:
            if not settings.database_url:
                raise ApiError(
                    503, "checkpoint_unavailable", "Workflow checkpoint storage is unavailable."
                )

            async def duplicate_lookup(scope_id: UUID, email: str) -> bool:
                return (
                    await db.scalar(
                        select(Customer.id).where(
                            Customer.scope_id == scope_id,
                            Customer.contact_email == email,
                        )
                    )
                ) is not None

            async def planner(_: NormalizedRequest) -> ProviderResult:
                raise PlannerError("Planning is not part of an approval resume")

            async with open_postgres_checkpointer(settings.database_url) as checkpointer:
                graph = build_planning_graph(
                    expected_scope_id=owner.scope_id,
                    expected_mode=run.mode,  # type: ignore[arg-type]
                    duplicate_email_lookup=duplicate_lookup,
                    planner=planner,
                    checkpointer=checkpointer,
                )
                result = await resume_approved_run(
                    db,
                    session_id=auth.session.id,
                    user_id=auth.user.id,
                    run_id=run.id,
                    plan_version=payload.plan_version,
                    plan_hash=payload.plan_hash,
                    graph=graph,
                )
                approval_id = UUID(str(result["approval_id"]))
            execution = await execute_approved_run(
                db,
                run_id=run.id,
                operator_session_id=owner.id,
                approver_session_id=auth.session.id,
                approver_user_id=auth.user.id,
                plan_version=payload.plan_version,
                plan_hash=payload.plan_hash,
            )
        report = await verify_and_report_run(
            db,
            run_id=run.id,
            actor_session_id=auth.session.id,
        )
    except RunUnavailableError as error:
        raise ApiError(404, "run_unavailable", "The run is unavailable.") from error
    except RunStateConflictError as error:
        raise ApiError(409, "approval_resume_conflict", str(error)) from error
    except ExecutionConflictError as error:
        raise ApiError(409, "execution_conflict", str(error)) from error
    return ApprovalResumeResponse(
        run_id=run.id,
        plan_version=payload.plan_version,
        plan_hash=payload.plan_hash,
        approval_id=approval_id,
        status=cast(Literal["EXECUTING", "COMPLETED", "FAILED"], report.status),
        approval_committed=True,
        execution_started=True,
        receipt_count=len(execution.receipts),
        failure_code=execution.failure_code,
    )


async def _decide(
    run_id: UUID,
    payload: ApprovalDecisionRequest,
    request: Request,
    auth: AuthContext,
    db: AsyncSession,
    decision: Literal["APPROVED", "REJECTED"],
) -> ApprovalDecisionResponse:
    require_csrf(request, auth)
    if auth.role != "approver" or auth.is_demo or auth.user is None:
        raise ApiError(403, "approver_required", "An authorized private approver is required.")

    run = await db.scalar(
        select(Run)
        .where(Run.id == run_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if run is None:
        raise ApiError(404, "run_unavailable", "The run is unavailable.")
    owner = await db.scalar(select(UserSession).where(UserSession.id == run.session_id))
    if owner is None or owner.role != "operator" or owner.user_id == auth.user.id:
        raise ApiError(
            403, "independent_approver_required", "A different private approver is required."
        )
    if run.status != "WAITING_APPROVAL" or run.current_plan_version != payload.plan_version:
        raise ApiError(409, "stale_plan", "The plan version is no longer current.")
    if decision == "REJECTED" and not (payload.reason and payload.reason.strip()):
        raise ApiError(422, "rejection_reason_required", "Explain why this request is rejected.")
    if decision == "APPROVED" and await record_owner(db, owner.id) is None:
        raise ApiError(
            409,
            "operator_session_inactive",
            "The requesting operator account is unavailable.",
        )
    plan = await _current_plan(db, run, lock=True)
    _validate_stored_plan(run, plan)
    if not hmac.compare_digest(plan.plan_hash, bytes.fromhex(payload.plan_hash)):
        raise ApiError(409, "stale_plan", "The plan digest does not match the current plan.")

    existing = await db.scalar(
        select(Approval).where(
            Approval.run_id == run.id, Approval.plan_version == plan.plan_version
        )
    )
    if existing is not None:
        raise ApiError(409, "decision_already_recorded", "A decision already exists for this plan.")
    approval = Approval(
        run_id=run.id,
        plan_version=plan.plan_version,
        plan_hash=plan.plan_hash,
        decision=decision,
        actor_session_id=auth.session.id,
        actor_user_id=auth.user.id,
        simulated=False,
        decided_at=datetime.now(UTC),
        reason=payload.reason.strip() if payload.reason else None,
    )
    db.add(approval)
    db.add(
        AuditEvent(
            run_id=run.id,
            actor_session_id=auth.session.id,
            event_type="approval_recorded" if decision == "APPROVED" else "run_rejected",
            metadata_json={"decision": decision, "plan_version": plan.plan_version},
        )
    )
    if decision == "REJECTED":
        run.status = "REJECTED"
    await db.commit()
    await db.refresh(approval)
    return ApprovalDecisionResponse(
        run_id=run.id,
        plan_version=plan.plan_version,
        plan_hash=plan.plan_hash.hex(),
        decision=decision,
        decided_at=approval.decided_at,
        simulated=False,
    )


async def _accessible_run(db: AsyncSession, *, run_id: UUID, auth: AuthContext) -> Run:
    query = select(Run).where(Run.id == run_id)
    if auth.role != "approver":
        if auth.role == "operator":
            query = query.join(UserSession, Run.session_id == UserSession.id).where(
                UserSession.user_id == auth.session.user_id, UserSession.role == "operator"
            )
        else:
            query = query.where(Run.session_id == auth.session.id)
    else:
        query = query.join(UserSession, UserSession.id == Run.session_id).where(
            UserSession.role == "operator",
            UserSession.user_id.is_not(None),
        )
    run = await db.scalar(query)
    if run is None:
        raise ApiError(404, "run_unavailable", "The run is unavailable.")
    return run


async def _current_plan(db: AsyncSession, run: Run, *, lock: bool = False) -> RunPlan:
    query = select(RunPlan).where(
        RunPlan.run_id == run.id, RunPlan.plan_version == run.current_plan_version
    )
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    plan = await db.scalar(query)
    if plan is None:
        raise ApiError(409, "plan_unavailable", "The current plan is unavailable.")
    return plan


def _validate_stored_plan(run: Run, plan: RunPlan) -> None:
    """Revalidate semantic policy and canonical digest before showing or approving."""
    try:
        normalized = NormalizedRequest.model_validate(plan.normalized_request)
        proposed = ProposedPlan.model_validate(plan.plan_json)
        validate_plan_semantics(normalized, proposed)
    except (ValueError, PlannerSemanticError) as error:
        raise ApiError(409, "plan_invalid", "The stored plan failed validation.") from error
    expected = canonical_plan_hash(
        run_id=str(run.id),
        plan_version=plan.plan_version,
        normalized_request=normalized.model_dump(mode="json"),
        plan=proposed.model_dump(mode="json"),
    )
    if (
        normalized.consent_confirmed is not True
        or plan.mode != run.mode
        or not hmac.compare_digest(plan.plan_hash, bytes.fromhex(expected))
    ):
        raise ApiError(409, "plan_invalid", "The stored plan failed validation.")
