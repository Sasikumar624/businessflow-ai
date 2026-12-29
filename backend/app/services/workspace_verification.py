"""Verify later approved revisions without invalidating original historical receipts."""

import hashlib
import json
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.graph import canonical_plan_hash
from app.db.models import Approval, Run, RunPlan, ToolReceipt, UserSession
from app.schemas.planning import NormalizedRequest, ProposedPlan
from app.schemas.workspace import ProfileChangeArguments, TaskChangeArguments
from app.services.policy import validate_plan_semantics


async def current_revision_matches(
    db: AsyncSession,
    *,
    table: str,
    record_id: UUID,
    scope_id: UUID,
    revision: int,
    values: dict[str, object],
    state: dict[str, object] | None = None,
) -> bool:
    receipts = await db.scalars(
        select(ToolReceipt)
        .where(
            ToolReceipt.record_table == table,
            ToolReceipt.record_id == record_id,
            ToolReceipt.effect_metadata["revision"].as_integer() == revision,
        )
        .limit(2)
    )
    for receipt in receipts:
        plan = await db.scalar(
            select(RunPlan).where(
                RunPlan.run_id == receipt.run_id, RunPlan.plan_version == receipt.plan_version
            )
        )
        run_scope = await db.scalar(
            select(UserSession.scope_id)
            .join(Run, Run.session_id == UserSession.id)
            .where(Run.id == receipt.run_id)
        )
        if plan is None or run_scope != scope_id:
            continue
        approval = await db.scalar(
            select(Approval.id).where(
                Approval.run_id == plan.run_id,
                Approval.plan_version == plan.plan_version,
                Approval.plan_hash == plan.plan_hash,
                Approval.decision == "APPROVED",
                Approval.simulated.is_(False),
            )
        )
        if approval is None:
            continue
        try:
            normalized = NormalizedRequest.model_validate(plan.normalized_request)
            proposed = ProposedPlan.model_validate(plan.plan_json)
            validate_plan_semantics(normalized, proposed)
        except ValueError:
            continue
        if plan.plan_hash.hex() != canonical_plan_hash(
            run_id=str(plan.run_id),
            plan_version=plan.plan_version,
            normalized_request=normalized.model_dump(mode="json"),
            plan=proposed.model_dump(mode="json"),
        ):
            continue
        step = next((s for s in proposed.steps if s.step_id == receipt.step_id), None)
        if (
            step is None
            or receipt.idempotency_key != f"{plan.run_id}:{plan.plan_version}:{step.step_id}"
        ):
            continue
        digest = hashlib.sha256(
            json.dumps(
                step.arguments.model_dump(mode="json"),
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).digest()
        if digest != receipt.arguments_hash:
            continue
        args = step.arguments
        if (
            isinstance(args, ProfileChangeArguments)
            and table == "customers"
            and args.customer_id == record_id
            and args.expected_revision + 1 == revision
            and args.profile.model_dump(mode="json") == values
        ):
            if state is not None:
                expected = {
                    "company_name": normalized.company_name,
                    "contact_name": normalized.contact_name,
                    "contact_email": normalized.contact_email,
                    "profile": values,
                    "archived": args.archive is True,
                }
                if args.details:
                    expected.update(args.details.model_dump())
                if (
                    state != expected
                    or receipt.effect_metadata.get("customer", expected) != expected
                ):
                    continue
            return True
        if (
            isinstance(args, TaskChangeArguments)
            and table == "onboarding_tasks"
            and (args.task_id is None or args.task_id == record_id)
            and args.expected_revision + 1 == revision
            and args.task.model_dump(mode="json") == values
        ):
            if state is not None and (state.get("archived") is not (args.archive is True)):
                continue
            return True
    return False
