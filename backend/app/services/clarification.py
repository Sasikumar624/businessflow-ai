"""Authorized saved intake and correction, preserving the original workspace snapshot."""

from typing import Literal, cast
from uuid import UUID

from psycopg import Error as CheckpointError
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.checkpoints import checkpoint_config, open_postgres_checkpointer
from app.core.config import get_settings
from app.core.errors import ApiError
from app.db.models import UserSession
from app.schemas.planning import OnboardingInput
from app.schemas.workspace import PlanningResult
from app.schemas.workspace_intake import ClarificationView, IntakeCorrection
from app.services.runs import (
    RunStateConflictError,
    RunUnavailableError,
    plan_private_intake,
)
from app.services.workspace_queries import accessible_plan_run


async def saved_clarification(
    db: AsyncSession, actor: UserSession, run_id: UUID
) -> ClarificationView:
    """Read the current checkpoint only after authorizing the persisted run."""
    run = await accessible_plan_run(db, actor, run_id)
    owner = await db.get(UserSession, run.session_id)
    database_url = get_settings().database_url
    if owner is None or not database_url:
        raise ApiError(503, "clarification_unavailable", "Saved intake is unavailable.")
    try:
        async with open_postgres_checkpointer(database_url) as saver:
            checkpoint = await saver.aget_tuple(checkpoint_config(run.id))
    except CheckpointError as error:
        raise ApiError(
            503, "checkpoint_unavailable", "Saved intake is temporarily unavailable."
        ) from error
    values = checkpoint.checkpoint["channel_values"] if checkpoint else {}
    if (
        values.get("run_id") != str(run.id)
        or values.get("session_id") != str(owner.id)
        or values.get("scope_id") != str(owner.scope_id)
        or values.get("plan_version") != run.current_plan_version
    ):
        raise ApiError(
            409, "intake_state_changed", "Reload this request to read its current intake."
        )
    try:
        intake = OnboardingInput.model_validate(values.get("onboarding_input"))
    except ValueError as error:
        raise ApiError(
            409, "intake_unavailable", "This request has no editable onboarding intake."
        ) from error
    missing = values.get("missing_fields", [])
    reason = values.get("clarification_code")
    can_correct = (
        actor.role == "operator"
        and actor.user_id == owner.user_id
        and actor.mode == run.mode == "live"
        and (
            run.status in {"NEEDS_INPUT", "WAITING_APPROVAL"}
            or (run.status == "FAILED" and run.failure_stage in {"prepare", "plan", "validate"})
        )
    )
    return ClarificationView(
        run_id=run.id,
        status=run.status,
        plan_version=run.current_plan_version or 0,
        intake=intake,
        missing_fields=[item for item in missing if isinstance(item, str)]
        if isinstance(missing, list)
        else [],
        clarification_code=reason if isinstance(reason, str) else None,
        failure_code=run.failure_code,
        can_correct=can_correct,
    )


async def correct_intake(
    db: AsyncSession, actor: UserSession, run_id: UUID, payload: IntakeCorrection
) -> PlanningResult:
    """Replan with fresh consent and a version check; never replan executed effects."""
    saved = await saved_clarification(db, actor, run_id)
    if not saved.can_correct or saved.plan_version != payload.expected_version:
        raise ApiError(
            409, "correction_unavailable", "This request changed or cannot be corrected."
        )
    intake = saved.intake.model_copy(
        update={
            "company_name": payload.company_name,
            "contact_name": payload.contact_name,
            "contact_email": payload.contact_email,
            "request_text": payload.request_text,
            "consent_confirmed": payload.consent_confirmed,
        }
    )
    database_url = get_settings().database_url
    if not database_url:
        raise ApiError(503, "database_unavailable", "Workflow storage is unavailable.")
    try:
        run, result = await plan_private_intake(
            db,
            session_id=actor.id,
            scope_id=actor.scope_id,
            onboarding_input=intake,
            database_url=database_url,
            run_id=run_id,
            expected_version=payload.expected_version,
        )
    except RunStateConflictError as error:
        raise ApiError(
            409, "run_state_conflict", "Reload the current request before correcting it."
        ) from error
    except RunUnavailableError as error:
        raise ApiError(404, "run_unavailable", "Request unavailable.") from error
    return PlanningResult(
        run_id=run.id,
        status=result["status"],
        mode=cast(Literal["live", "replay"], run.mode),
        plan_version=result.get("plan_version"),
        failure_code=result.get("failure_code"),
        missing_fields=result.get("missing_fields", []),
    )
