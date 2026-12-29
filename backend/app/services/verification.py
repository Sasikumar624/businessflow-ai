"""Verify committed sandbox effects and build deterministic run reports."""

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.graph import canonical_plan_hash
from app.core.logging import emit_event
from app.db.models import (
    AuditEvent,
    CrmRecord,
    Customer,
    EmailOutbox,
    ExecutionClaim,
    Run,
    RunPlan,
    StepAttempt,
    ToolReceipt,
    UserSession,
)
from app.db.workspace_models import OnboardingTask
from app.schemas.planning import (
    CreateCustomerArguments,
    DraftWelcomeEmailArguments,
    NormalizedRequest,
    ProposedPlan,
    UpsertCrmArguments,
)
from app.schemas.workspace import ProfileChangeArguments, TaskChangeArguments
from app.services.policy import validate_plan_semantics
from app.services.workspace_effects import customer_state
from app.services.workspace_verification import current_revision_matches

EXPECTED_TABLES = {
    "create_customer": "customers",
    "upsert_crm": "crm_records",
    "draft_welcome_email": "email_outbox",
    "update_customer_profile": "customers",
    "apply_onboarding_task": "onboarding_tasks",
}


@dataclass(frozen=True)
class RunReportData:
    """Deterministic run status and effect counts from persisted evidence."""

    run_id: UUID
    status: str
    mode: str
    verification_passed: bool
    customers_created: int
    crm_records_written: int
    email_drafts_created: int
    emails_sent: int
    receipt_count: int
    attempt_count: int
    failure_code: str | None
    plan_version: int
    plan_hash: str
    steps: list[dict[str, object]]


async def verify_and_report_run(
    session: AsyncSession,
    *,
    run_id: UUID,
    actor_session_id: UUID,
    finalize: bool = True,
) -> RunReportData:
    """Verify current receipts against actual rows, and complete only on full evidence."""
    run = await session.scalar(select(Run).where(Run.id == run_id).with_for_update())
    if run is None:
        raise ValueError("Run is unavailable")
    plan = await session.scalar(
        select(RunPlan).where(
            RunPlan.run_id == run_id,
            RunPlan.plan_version == run.current_plan_version,
        )
    )
    if plan is None:
        raise ValueError("Run plan is unavailable")
    receipts = list(
        await session.scalars(
            select(ToolReceipt).where(
                ToolReceipt.run_id == run_id,
                ToolReceipt.plan_version == plan.plan_version,
            )
        )
    )
    attempts = list(
        await session.scalars(
            select(StepAttempt).where(
                StepAttempt.run_id == run_id,
                StepAttempt.plan_version == plan.plan_version,
            )
        )
    )
    complete = False
    if run.status == "EXECUTING":
        complete = await _all_effects_match(session, run_id=run_id, plan=plan, receipts=receipts)
        if finalize:
            if complete:
                run.status = "COMPLETED"
                run.failure_stage = None
                run.failure_code = None
            else:
                run.status = "FAILED"
                run.failure_stage = "verify"
                run.failure_code = "verification_failed"
            claim = await session.scalar(
                select(ExecutionClaim).where(ExecutionClaim.run_id == run_id).with_for_update()
            )
            if claim is not None:
                claim.lease_expires_at = datetime.now(UTC)
            session.add(
                AuditEvent(
                    run_id=run.id,
                    actor_session_id=actor_session_id,
                    event_type="verification_passed" if complete else "verification_failed",
                    metadata_json={"receipt_count": len(receipts), "attempt_count": len(attempts)},
                )
            )
            await session.commit()
            emit_event(
                "verification_finished",
                run_id=run_id,
                status=run.status,
                plan_version=plan.plan_version,
                error_code=run.failure_code,
            )
    verified_receipts = {
        receipt.step_id: await _all_effects_match(
            session, run_id=run_id, plan=plan, receipts=receipts, step_id=receipt.step_id
        )
        for receipt in receipts
    }
    counts = await _verified_effect_counts(
        session, [receipt for receipt in receipts if verified_receipts[receipt.step_id]]
    )
    try:
        report_steps = ProposedPlan.model_validate(plan.plan_json).steps
    except ValueError:
        report_steps = []
    by_step_attempts: dict[str, list[StepAttempt]] = {}
    for attempt in sorted(attempts, key=lambda item: (item.cycle, item.attempt_number)):
        by_step_attempts.setdefault(attempt.step_id, []).append(attempt)
    by_step_receipt = {receipt.step_id: receipt for receipt in receipts}
    claim = await session.get(ExecutionClaim, run_id)
    active_lease = claim is not None and claim.lease_expires_at > datetime.now(UTC)
    steps: list[dict[str, object]] = []
    for step in report_steps:
        step_attempts = by_step_attempts.get(step.step_id, [])
        last_outcome = step_attempts[-1].outcome if step_attempts else None
        receipt = by_step_receipt.get(step.step_id)
        state = "PENDING"
        step_verified = verified_receipts.get(step.step_id, False)
        if receipt is not None and step_verified:
            state = "SUCCEEDED"
        elif receipt is not None:
            state = "FAILED"
        elif last_outcome == "STARTED":
            state = "IN_PROGRESS" if run.status == "EXECUTING" and active_lease else "UNKNOWN"
        elif last_outcome == "TIMED_OUT":
            state = "UNKNOWN"
        elif last_outcome in {"FAILED", "SUCCEEDED"}:
            state = "FAILED"
        steps.append(
            {
                "step_id": step.step_id,
                "tool": step.tool,
                "state": state,
                "attempts": [
                    {
                        "step_id": item.step_id,
                        "cycle": item.cycle,
                        "attempt_number": item.attempt_number,
                        "outcome": item.outcome,
                        "error_code": item.error_code,
                        "started_at": item.started_at,
                        "finished_at": item.finished_at,
                    }
                    for item in step_attempts
                ],
                "receipt": (
                    {
                        "receipt_id": receipt.id,
                        "record_table": receipt.record_table,
                        "record_id": receipt.record_id,
                        "committed_at": receipt.committed_at,
                        "verified": step_verified,
                    }
                    if receipt is not None
                    else None
                ),
            }
        )
    return RunReportData(
        run_id=run.id,
        status=run.status,
        mode=run.mode,
        verification_passed=complete
        or (
            run.status == "COMPLETED"
            and await _all_effects_match(session, run_id=run_id, plan=plan, receipts=receipts)
        ),
        customers_created=counts[0],
        crm_records_written=counts[1],
        email_drafts_created=counts[2],
        emails_sent=0,
        receipt_count=len(receipts),
        attempt_count=len(attempts),
        failure_code=run.failure_code,
        plan_version=plan.plan_version,
        plan_hash=plan.plan_hash.hex(),
        steps=steps,
    )


async def _all_effects_match(
    session: AsyncSession,
    *,
    run_id: UUID,
    plan: RunPlan,
    receipts: list[ToolReceipt],
    step_id: str | None = None,
) -> bool:
    """Verify a whole plan or one effect without depending on the run's final state."""
    try:
        request = NormalizedRequest.model_validate(plan.normalized_request)
        proposed = ProposedPlan.model_validate(plan.plan_json)
        validate_plan_semantics(request, proposed)
    except ValueError:
        return False
    if plan.plan_hash.hex() != canonical_plan_hash(
        run_id=str(run_id),
        plan_version=plan.plan_version,
        normalized_request=request.model_dump(mode="json"),
        plan=proposed.model_dump(mode="json"),
    ):
        return False
    if len({r.step_id for r in receipts}) != len(receipts):
        return False
    if step_id is None and len(receipts) != len(proposed.steps):
        return False
    selected_steps = [step for step in proposed.steps if step_id is None or step.step_id == step_id]
    if not selected_steps:
        return False
    by_step = {receipt.step_id: receipt for receipt in receipts}
    for step in selected_steps:
        receipt = by_step.get(step.step_id)
        expected_hash = hashlib.sha256(
            json.dumps(
                step.arguments.model_dump(mode="json"),
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).digest()
        if (
            receipt is None
            or receipt.record_table != EXPECTED_TABLES[step.step_id]
            or receipt.arguments_hash != expected_hash
            or receipt.idempotency_key != f"{run_id}:{plan.plan_version}:{step.step_id}"
        ):
            return False
        scope = await session.scalar(
            select(UserSession.scope_id)
            .join(Run, Run.session_id == UserSession.id)
            .where(Run.id == run_id)
        )
        if isinstance(step.arguments, ProfileChangeArguments):
            customer = await session.get(Customer, receipt.record_id)
            if (
                customer is None
                or customer.scope_id != scope
                or customer.id != step.arguments.customer_id
                or receipt.effect_metadata.get("profile")
                != step.arguments.profile.model_dump(mode="json")
                or receipt.effect_metadata.get("revision") != step.arguments.expected_revision + 1
            ):
                return False
            if customer.revision < step.arguments.expected_revision + 1 or (
                customer.revision == step.arguments.expected_revision + 1
                and (
                    customer.profile != step.arguments.profile.model_dump(mode="json")
                    or customer.archived is not (step.arguments.archive is True)
                    or (
                        step.arguments.details is not None
                        and any(
                            getattr(customer, key) != value
                            for key, value in step.arguments.details.model_dump().items()
                        )
                    )
                )
            ):
                return False
            if (
                customer.revision > step.arguments.expected_revision + 1
                and not await current_revision_matches(
                    session,
                    table="customers",
                    record_id=customer.id,
                    scope_id=customer.scope_id,
                    revision=customer.revision,
                    values=customer.profile,
                    state=customer_state(customer),
                )
            ):
                return False
            if (
                customer.revision == step.arguments.expected_revision + 1
                and not await current_revision_matches(
                    session,
                    table="customers",
                    record_id=customer.id,
                    scope_id=customer.scope_id,
                    revision=customer.revision,
                    values=customer.profile,
                    state=customer_state(customer),
                )
            ):
                return False
            continue
        if isinstance(step.arguments, TaskChangeArguments):
            task = await session.get(OnboardingTask, receipt.record_id)
            if (
                task is None
                or task.scope_id != scope
                or task.customer_id != step.arguments.customer_id
                or receipt.effect_metadata.get("task")
                != step.arguments.task.model_dump(mode="json")
                or receipt.effect_metadata.get("revision") != step.arguments.expected_revision + 1
            ):
                return False
            if task.revision < step.arguments.expected_revision + 1:
                return False
            if task.revision == step.arguments.expected_revision + 1:
                from app.schemas.workspace import TaskValues

                values = TaskValues.model_validate(
                    {key: getattr(task, key) for key in TaskValues.model_fields}
                )
                if values != step.arguments.task or task.archived is not (
                    step.arguments.archive is True
                ):
                    return False
            if task.revision > step.arguments.expected_revision + 1:
                from app.schemas.workspace import TaskValues

                current_values = TaskValues.model_validate(
                    {key: getattr(task, key) for key in TaskValues.model_fields}
                ).model_dump(mode="json")
                if not await current_revision_matches(
                    session,
                    table="onboarding_tasks",
                    record_id=task.id,
                    scope_id=task.scope_id,
                    revision=task.revision,
                    values=current_values,
                    state={"archived": task.archived},
                ):
                    return False
            continue
        if step.step_id == "create_customer":
            customer = await session.get(Customer, receipt.record_id)
            if request.workspace and (
                receipt.effect_metadata.get("workspace")
                != request.workspace.model_dump(mode="json")
                or (
                    customer
                    and customer.revision == 1
                    and customer.profile != request.workspace.profile.model_dump(mode="json")
                )
            ):
                return False
            if customer and request.workspace:
                if customer.revision > 1 and not await current_revision_matches(
                    session,
                    table="customers",
                    record_id=customer.id,
                    scope_id=customer.scope_id,
                    revision=customer.revision,
                    values=customer.profile,
                    state=customer_state(customer),
                ):
                    return False
                task_ids = receipt.effect_metadata.get("initial_task_ids")
                if (
                    not isinstance(task_ids, list)
                    or not all(isinstance(item, str) for item in task_ids)
                    or len(task_ids) != len(request.workspace.tasks)
                    or len(set(task_ids)) != len(task_ids)
                ):
                    return False
                for task_id, expected_task in zip(task_ids, request.workspace.tasks, strict=True):
                    try:
                        initial_task = await session.get(OnboardingTask, UUID(str(task_id)))
                    except ValueError:
                        return False
                    if (
                        initial_task is None
                        or initial_task.customer_id != customer.id
                        or initial_task.scope_id != customer.scope_id
                    ):
                        return False
                    from app.schemas.workspace import TaskValues

                    current_values = TaskValues.model_validate(
                        {key: getattr(initial_task, key) for key in TaskValues.model_fields}
                    ).model_dump(mode="json")
                    if initial_task.revision == 1 and current_values != expected_task.model_dump(
                        mode="json"
                    ):
                        return False
                    if initial_task.revision > 1 and not await current_revision_matches(
                        session,
                        table="onboarding_tasks",
                        record_id=initial_task.id,
                        scope_id=initial_task.scope_id,
                        revision=initial_task.revision,
                        values=current_values,
                        state={"archived": initial_task.archived},
                    ):
                        return False
            args_customer = step.arguments
            if (
                not isinstance(args_customer, CreateCustomerArguments)
                or customer is None
                or customer.scope_id
                != await session.scalar(
                    select(UserSession.scope_id)
                    .join(Run, Run.session_id == UserSession.id)
                    .where(Run.id == run_id)
                )
                or (
                    customer.revision == 1
                    and (
                        customer.company_name != args_customer.company_name
                        or customer.contact_name != args_customer.contact_name
                        or customer.contact_email != args_customer.contact_email
                        or customer.archived
                    )
                )
            ):
                return False
            if customer.revision > 1 and not await current_revision_matches(
                session,
                table="customers",
                record_id=customer.id,
                scope_id=customer.scope_id,
                revision=customer.revision,
                values=customer.profile,
                state=customer_state(customer),
            ):
                return False
        elif step.step_id == "upsert_crm":
            crm = await session.get(CrmRecord, receipt.record_id)
            args_crm = step.arguments
            if (
                not isinstance(args_crm, UpsertCrmArguments)
                or crm is None
                or crm.status != "ONBOARDED"
            ):
                return False
            customer = await session.get(Customer, crm.customer_id)
            if (
                customer is None
                or customer.scope_id
                != await session.scalar(
                    select(UserSession.scope_id)
                    .join(Run, Run.session_id == UserSession.id)
                    .where(Run.id == run_id)
                )
                or crm.fields.get("contact_email") != args_crm.contact_email
            ):
                return False
            if (
                customer.contact_email != args_crm.contact_email
                and not await current_revision_matches(
                    session,
                    table="customers",
                    record_id=customer.id,
                    scope_id=customer.scope_id,
                    revision=customer.revision,
                    values=customer.profile,
                    state=customer_state(customer),
                )
            ):
                return False
        else:
            draft = await session.get(EmailOutbox, receipt.record_id)
            args_email = step.arguments
            if (
                not isinstance(args_email, DraftWelcomeEmailArguments)
                or draft is None
                or draft.run_id != run_id
                or draft.plan_version != plan.plan_version
                or draft.step_id != step.step_id
                or draft.status != "DRAFT"
                or draft.recipient != args_email.contact_email
                or draft.subject != args_email.subject
                or draft.body != args_email.body
            ):
                return False
    return True


async def _verified_effect_counts(
    session: AsyncSession, receipts: list[ToolReceipt]
) -> tuple[int, int, int]:
    """Count only receipt targets that still exist in the sandbox tables."""
    counts = {"customers": 0, "crm_records": 0, "email_outbox": 0}
    for receipt in receipts:
        customer = await session.get(Customer, receipt.record_id)
        crm = await session.get(CrmRecord, receipt.record_id)
        draft = await session.get(EmailOutbox, receipt.record_id)
        if (
            receipt.record_table == "customers"
            and receipt.step_id == "create_customer"
            and customer is not None
        ):
            counts["customers"] += 1
        elif receipt.record_table == "crm_records" and crm is not None:
            counts["crm_records"] += 1
        elif receipt.record_table == "email_outbox" and draft is not None:
            counts["email_outbox"] += 1
    return counts["customers"], counts["crm_records"], counts["email_outbox"]
