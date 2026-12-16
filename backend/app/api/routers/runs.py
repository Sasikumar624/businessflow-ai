"""Run plan preview and version-bound human approval decisions."""

import hmac
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.graph import canonical_plan_hash
from app.api.dependencies import AuthContext, get_auth_context, require_csrf
from app.api.schemas.approvals import (
    ApprovalDecisionRequest,
    ApprovalDecisionResponse,
    PlanPreview,
)
from app.core.errors import ApiError
from app.db.models import Approval, Run, RunPlan, UserSession
from app.db.session import get_db_session
from app.llm.errors import PlannerSemanticError
from app.schemas.planning import NormalizedRequest, ProposedPlan
from app.services.policy import validate_plan_semantics

router = APIRouter(prefix="/api/v1/runs", tags=["runs"])
DbSession = Annotated[AsyncSession, Depends(get_db_session)]
CurrentAuth = Annotated[AuthContext, Depends(get_auth_context)]


@router.get("/{run_id}/plan", response_model=PlanPreview)
async def preview_plan(run_id: UUID, auth: CurrentAuth, db: DbSession) -> PlanPreview:
    """Return the persisted exact plan only to its owner or an authorized approver."""
    run = await _accessible_run(db, run_id=run_id, auth=auth)
    if run.status != "WAITING_APPROVAL" or run.current_plan_version is None:
        raise ApiError(409, "run_not_waiting_approval", "The run has no pending plan.")
    plan = await _current_plan(db, run)
    _validate_stored_plan(run, plan)
    return PlanPreview(
        run_id=run.id,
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

    run = await db.scalar(select(Run).where(Run.id == run_id).with_for_update())
    if run is None:
        raise ApiError(404, "run_unavailable", "The run is unavailable.")
    owner = await db.scalar(select(UserSession).where(UserSession.id == run.session_id))
    if owner is None or owner.role != "operator" or owner.user_id == auth.user.id:
        raise ApiError(
            403, "independent_approver_required", "A different private approver is required."
        )
    if run.status != "WAITING_APPROVAL" or run.current_plan_version != payload.plan_version:
        raise ApiError(409, "stale_plan", "The plan version is no longer current.")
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
    )
    db.add(approval)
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
        query = query.with_for_update()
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
