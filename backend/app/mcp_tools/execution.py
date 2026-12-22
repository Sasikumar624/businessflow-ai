"""Authorize a stored plan step and commit its sandbox row with a receipt."""

import hashlib
import hmac
import json
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.graph import canonical_plan_hash
from app.db.models import (
    Approval,
    CrmRecord,
    Customer,
    EmailOutbox,
    ExecutionClaim,
    Run,
    RunPlan,
    StepAttempt,
    ToolReceipt,
    User,
    UserSession,
)
from app.db.workspace_models import OnboardingTask
from app.llm.errors import PlannerSemanticError
from app.mcp_tools.contracts import ToolInvocation, ToolReceiptResult
from app.schemas.planning import (
    CreateCustomerArguments,
    DraftWelcomeEmailArguments,
    NormalizedRequest,
    ProposedPlan,
    UpsertCrmArguments,
)
from app.schemas.workspace import ProfileChangeArguments, TaskChangeArguments
from app.services.ownership import duplicate_customer, record_owner
from app.services.policy import validate_plan_semantics
from app.services.workspace_effects import apply_workspace_change, initialize_workspace

ToolName = Literal[
    "create_customer",
    "upsert_crm",
    "draft_welcome_email",
    "update_customer_profile",
    "apply_onboarding_task",
]
ToolArguments = (
    CreateCustomerArguments
    | UpsertCrmArguments
    | DraftWelcomeEmailArguments
    | ProfileChangeArguments
    | TaskChangeArguments
)


class ToolExecutionDenied(Exception):
    """A stable, non-sensitive policy denial suitable for an MCP tool result."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


async def execute_approved_step(
    session: AsyncSession,
    *,
    invocation: ToolInvocation,
    tool: ToolName,
    arguments: ToolArguments,
) -> ToolReceiptResult:
    """Validate authorization and arguments, then commit effect and receipt together."""
    run = await session.scalar(
        select(Run)
        .where(Run.id == invocation.run_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if (
        run is None
        or run.status != "EXECUTING"
        or run.current_plan_version != invocation.plan_version
    ):
        raise ToolExecutionDenied("execution_not_authorized")

    requester = await record_owner(session, run.session_id, lock=True)
    if (
        requester is None
        or requester.role != "operator"
        or requester.scope_id != invocation.scope_id
    ):
        raise ToolExecutionDenied("execution_not_authorized")

    plan = await session.scalar(
        select(RunPlan)
        .where(
            RunPlan.run_id == invocation.run_id,
            RunPlan.plan_version == invocation.plan_version,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    expected_hash = bytes.fromhex(invocation.plan_hash)
    if plan is None or plan.plan_hash != expected_hash or plan.mode != run.mode:
        raise ToolExecutionDenied("execution_not_authorized")

    try:
        normalized = NormalizedRequest.model_validate(plan.normalized_request)
        proposed = ProposedPlan.model_validate(plan.plan_json)
    except ValueError as error:
        raise ToolExecutionDenied("execution_not_authorized") from error
    try:
        validate_plan_semantics(normalized, proposed)
    except (PlannerSemanticError, ValueError) as error:
        raise ToolExecutionDenied("execution_not_authorized") from error
    canonical_hash = canonical_plan_hash(
        run_id=str(invocation.run_id),
        plan_version=invocation.plan_version,
        normalized_request=normalized.model_dump(mode="json"),
        plan=proposed.model_dump(mode="json"),
    )
    if normalized.consent_confirmed is not True or canonical_hash != invocation.plan_hash:
        raise ToolExecutionDenied("execution_not_authorized")

    approval = await session.scalar(
        select(Approval)
        .where(
            Approval.run_id == invocation.run_id,
            Approval.plan_version == invocation.plan_version,
            Approval.decision == "APPROVED",
            Approval.plan_hash == expected_hash,
            Approval.simulated.is_(False),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if (
        approval is None
        or approval.actor_user_id == requester.user_id
        or not await _active_approver(session, approval)
    ):
        raise ToolExecutionDenied("execution_not_authorized")

    claim = await session.scalar(
        select(ExecutionClaim)
        .where(ExecutionClaim.run_id == invocation.run_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if (
        claim is None
        or claim.lease_expires_at <= datetime.now(UTC)
        or not hmac.compare_digest(
            claim.owner_token_hash,
            hashlib.sha256(invocation.claim_token.encode("utf-8")).digest(),
        )
        or claim.fencing_counter != invocation.fencing_counter
    ):
        raise ToolExecutionDenied("execution_not_authorized")

    step_id = tool
    step = next((candidate for candidate in proposed.steps if candidate.step_id == step_id), None)
    if step is None or step.arguments.model_dump(mode="json") != arguments.model_dump(mode="json"):
        raise ToolExecutionDenied("plan_arguments_mismatch")

    arguments_json = json.dumps(
        arguments.model_dump(mode="json"), ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    arguments_hash = hashlib.sha256(arguments_json.encode("utf-8")).digest()
    idempotency_key = f"{invocation.run_id}:{invocation.plan_version}:{step_id}"
    existing = await session.scalar(
        select(ToolReceipt)
        .where(
            ToolReceipt.run_id == invocation.run_id,
            ToolReceipt.plan_version == invocation.plan_version,
            ToolReceipt.step_id == step_id,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if existing is not None:
        if existing.arguments_hash != arguments_hash or existing.idempotency_key != idempotency_key:
            raise ToolExecutionDenied("idempotency_conflict")
        if not await _receipt_target_exists(session, existing, invocation.scope_id):
            raise ToolExecutionDenied("receipt_target_missing")
        return _receipt_result(existing)

    customer: Customer | None = None
    if tool in {"upsert_crm", "draft_welcome_email"}:
        assert isinstance(arguments, (UpsertCrmArguments, DraftWelcomeEmailArguments))
        customer_receipt = await _prior_receipt(
            session, invocation, step_id="create_customer", record_table="customers"
        )
        customer = await session.scalar(
            select(Customer).where(
                Customer.id == customer_receipt.record_id,
                Customer.scope_id == invocation.scope_id,
            )
        )
        if customer is None or customer.contact_email != arguments.contact_email:
            raise ToolExecutionDenied("step_dependency_missing")

    if tool == "draft_welcome_email" and any(item.tool == "upsert_crm" for item in proposed.steps):
        await _prior_receipt(session, invocation, step_id="upsert_crm", record_table="crm_records")

    now = datetime.now(UTC)
    metadata: dict[str, object] = {}
    if isinstance(arguments, (ProfileChangeArguments, TaskChangeArguments)):
        try:
            record_table, record_id, metadata = await apply_workspace_change(
                session, invocation.scope_id, arguments
            )
        except ValueError as error:
            raise ToolExecutionDenied("effect_conflict") from error
    elif tool == "create_customer":
        assert isinstance(arguments, CreateCustomerArguments)
        await session.scalar(
            select(User.id)
            .where(User.id == requester.user_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if await duplicate_customer(session, invocation.scope_id, arguments.contact_email):
            raise ToolExecutionDenied("duplicate_customer")
        customer_effect = Customer(
            scope_id=invocation.scope_id,
            company_name=arguments.company_name,
            contact_name=arguments.contact_name,
            contact_email=arguments.contact_email,
        )
        session.add(customer_effect)
        await session.flush()
        initial_task_ids = await initialize_workspace(
            session, customer_effect, normalized.workspace
        )
        if normalized.workspace:
            metadata = {
                "workspace": normalized.workspace.model_dump(mode="json"),
                "initial_task_ids": initial_task_ids,
            }
        record_table = "customers"
        record_id = customer_effect.id
    elif tool == "upsert_crm":
        assert isinstance(arguments, UpsertCrmArguments) and customer is not None
        crm_effect = await session.scalar(
            select(CrmRecord)
            .where(CrmRecord.scope_id == invocation.scope_id, CrmRecord.customer_id == customer.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        fields: dict[str, object] = {
            "company_name": customer.company_name,
            "contact_email": customer.contact_email,
        }
        if crm_effect is None:
            crm_effect = CrmRecord(
                scope_id=invocation.scope_id,
                customer_id=customer.id,
                status="ONBOARDED",
                fields=fields,
            )
            session.add(crm_effect)
        else:
            crm_effect.status = "ONBOARDED"
            crm_effect.fields = fields
        await session.flush()
        record_table = "crm_records"
        record_id = crm_effect.id
    else:
        assert isinstance(arguments, DraftWelcomeEmailArguments) and customer is not None
        draft_effect = EmailOutbox(
            scope_id=invocation.scope_id,
            customer_id=customer.id,
            run_id=invocation.run_id,
            plan_version=invocation.plan_version,
            step_id=step_id,
            recipient=arguments.contact_email,
            subject=arguments.subject,
            body=arguments.body,
            status="DRAFT",
        )
        session.add(draft_effect)
        await session.flush()
        record_table = "email_outbox"
        record_id = draft_effect.id

    receipt = ToolReceipt(
        run_id=invocation.run_id,
        plan_version=invocation.plan_version,
        step_id=step_id,
        idempotency_key=idempotency_key,
        arguments_hash=arguments_hash,
        record_table=record_table,
        record_id=record_id,
        effect_metadata={
            "status": "DRAFT" if tool == "draft_welcome_email" else "SUCCEEDED",
            **metadata,
        },
    )
    session.add(receipt)
    attempt = await session.scalar(
        select(StepAttempt)
        .where(
            StepAttempt.run_id == invocation.run_id,
            StepAttempt.plan_version == invocation.plan_version,
            StepAttempt.step_id == step_id,
            StepAttempt.outcome == "STARTED",
        )
        .order_by(StepAttempt.cycle.desc(), StepAttempt.attempt_number.desc())
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if attempt is None:
        attempt = StepAttempt(
            run_id=invocation.run_id,
            plan_version=invocation.plan_version,
            step_id=step_id,
            cycle=1,
            attempt_number=1,
            outcome="SUCCEEDED",
            started_at=now,
            finished_at=now,
        )
        session.add(attempt)
    else:
        attempt.outcome = "SUCCEEDED"
        attempt.error_code = None
        attempt.finished_at = now
    await session.flush()
    return _receipt_result(receipt)


async def _active_principal(session: AsyncSession, session_id: UUID) -> UserSession | None:
    """Return an active private session whose principal still holds the same role."""
    return await session.scalar(
        select(UserSession)
        .join(User, User.id == UserSession.user_id)
        .where(
            UserSession.id == session_id,
            UserSession.role == "operator",
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > datetime.now(UTC),
            User.role == "operator",
            User.is_active.is_(True),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )


async def _active_approver(session: AsyncSession, approval: Approval) -> bool:
    """Confirm the recorded approver session and active principal still match."""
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


async def _prior_receipt(
    session: AsyncSession,
    invocation: ToolInvocation,
    *,
    step_id: str,
    record_table: str,
) -> ToolReceipt:
    """Resolve a downstream customer reference through an earlier same-plan receipt."""
    receipt = await session.scalar(
        select(ToolReceipt).where(
            ToolReceipt.run_id == invocation.run_id,
            ToolReceipt.plan_version == invocation.plan_version,
            ToolReceipt.step_id == step_id,
            ToolReceipt.record_table == record_table,
        )
    )
    if receipt is None:
        raise ToolExecutionDenied("step_dependency_missing")
    if not await _receipt_target_exists(session, receipt, invocation.scope_id):
        raise ToolExecutionDenied("step_dependency_missing")
    return receipt


async def _receipt_target_exists(
    session: AsyncSession,
    receipt: ToolReceipt,
    scope_id: UUID,
) -> bool:
    """Confirm a receipt still points to a real row in the invocation's scope."""
    if receipt.record_table == "customers":
        row = await session.scalar(
            select(Customer.id).where(
                Customer.id == receipt.record_id,
                Customer.scope_id == scope_id,
            )
        )
    elif receipt.record_table == "crm_records":
        row = await session.scalar(
            select(CrmRecord.id).where(
                CrmRecord.id == receipt.record_id,
                CrmRecord.scope_id == scope_id,
            )
        )
    elif receipt.record_table == "email_outbox":
        row = await session.scalar(
            select(EmailOutbox.id).where(
                EmailOutbox.id == receipt.record_id,
                EmailOutbox.scope_id == scope_id,
                EmailOutbox.status == "DRAFT",
            )
        )
    elif receipt.record_table == "onboarding_tasks":
        row = await session.scalar(
            select(OnboardingTask.id).where(
                OnboardingTask.id == receipt.record_id, OnboardingTask.scope_id == scope_id
            )
        )
    else:
        row = None
    return row is not None


def _receipt_result(receipt: ToolReceipt) -> ToolReceiptResult:
    """Expose only receipt identifiers and the verified target row reference."""
    return ToolReceiptResult(
        receipt_id=receipt.id,
        idempotency_key=receipt.idempotency_key,
        step_id=receipt.step_id,
        record_table=receipt.record_table,
        record_id=receipt.record_id,
    )
