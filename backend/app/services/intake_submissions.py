"""Atomic, owner-bound intake reservation using durable run/audit metadata."""

import hashlib
import json
from uuid import UUID, uuid5

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.db.models import AuditEvent, Run, UserSession
from app.schemas.workspace_intake import WorkspaceIntake
from app.services.ownership import owned_run


async def reserve_intake(
    db: AsyncSession, actor: UserSession, payload: WorkspaceIntake
) -> tuple[Run, bool]:
    """Commit one reservation before inference; competing retries only read its result.

    The primary key serializes concurrent inserts. No transaction spans planning.
    A stopped planner leaves the same inspectable request for explicit correction.
    """
    if actor.user_id is None or actor.role != "operator":
        raise ApiError(403, "operator_required", "A private operator account is required.")
    run_id = uuid5(actor.user_id, str(payload.submission_id))
    digest = hashlib.sha256(
        json.dumps(
            payload.model_dump(mode="json", exclude={"submission_id"}),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
    ).hexdigest()
    created = await db.scalar(
        insert(Run)
        .values(id=run_id, session_id=actor.id, mode=actor.mode, status="QUEUED")
        .on_conflict_do_nothing(index_elements=[Run.id])
        .returning(Run.id)
    )
    if created:
        db.add(
            AuditEvent(
                run_id=run_id,
                actor_session_id=actor.id,
                event_type="intake_reserved",
                metadata_json={"payload_digest": digest},
            )
        )
        await db.commit()
    run = await owned_run(db, actor.id, run_id)
    reservation = await db.scalar(
        select(AuditEvent).where(
            AuditEvent.run_id == run_id,
            AuditEvent.event_type == "intake_reserved",
        )
    )
    if (
        run is None
        or reservation is None
        or reservation.metadata_json.get("payload_digest") != digest
    ):
        await db.rollback()
        raise ApiError(
            409,
            "submission_conflict",
            "This submission identity has different saved content. Open its request or deliberately start a new request.",
        )
    return run, created is not None


async def submission_run(db: AsyncSession, actor: UserSession, submission_id: UUID) -> Run:
    if actor.role != "operator" or actor.user_id is None:
        raise ApiError(403, "operator_required", "A private operator account is required.")
    run = await owned_run(db, actor.id, uuid5(actor.user_id, str(submission_id)))
    if run is None:
        raise ApiError(404, "submission_unavailable", "No saved request for this submission.")
    return run
