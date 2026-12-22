"""Authorize and run an approved plan through the private MCP sandbox."""

import asyncio
import hashlib
import hmac
import json
import secrets
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.graph import canonical_plan_hash
from app.core.config import get_settings
from app.core.logging import emit_event
from app.db.models import (
    Approval,
    AuditEvent,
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
from app.mcp_tools.client import McpToolCallError, McpToolClient, McpTransportError
from app.mcp_tools.contracts import ToolInvocation, ToolReceiptResult
from app.schemas.planning import NormalizedRequest, PlanStep, ProposedPlan
from app.services.ownership import record_owner
from app.services.policy import validate_plan_semantics

MAX_TOOL_ATTEMPTS = 3
LEASE_SECONDS = 90
RETRYABLE_TOOL_ERRORS = frozenset({"tool_unavailable"})
ToolClientFactory = Callable[..., McpToolClient]
SleepOperation = Callable[[float], Awaitable[None]]


class ExecutionConflictError(Exception):
    """The run, approval, plan, or lease is not eligible for execution."""


class ExecutionResult:
    """Sanitized result of one bounded ordered execution attempt."""

    def __init__(
        self,
        *,
        status: Literal["EXECUTING", "FAILED"],
        receipts: list[ToolReceiptResult],
        failure_code: str | None = None,
    ) -> None:
        self.status = status
        self.receipts = receipts
        self.failure_code = failure_code


async def execute_approved_run(
    session: AsyncSession,
    *,
    run_id: UUID,
    operator_session_id: UUID,
    approver_session_id: UUID,
    approver_user_id: UUID,
    plan_version: int,
    plan_hash: str,
    recovery: bool = False,
    client_factory: ToolClientFactory = McpToolClient,
    sleep: SleepOperation = asyncio.sleep,
) -> ExecutionResult:
    """Claim an exact approved plan and execute its ordered MCP steps.

    Business writes and receipts remain inside MCP transactions. This service only
    coordinates database leases, durable attempt states and bounded retries.
    """
    invocation, plan, cycle = await _claim_execution(
        session,
        run_id=run_id,
        operator_session_id=operator_session_id,
        approver_session_id=approver_session_id,
        approver_user_id=approver_user_id,
        plan_version=plan_version,
        plan_hash=plan_hash,
        recovery=recovery,
    )
    receipts: list[ToolReceiptResult] = []
    emit_event("execution_claimed", run_id=run_id, plan_version=plan_version, cycle=cycle)
    settings = get_settings()
    if settings.database_url is None:
        await _fail_run(session, invocation, "execution_database_unavailable")
        return ExecutionResult(
            status="FAILED", receipts=receipts, failure_code="execution_database_unavailable"
        )

    for step in plan.steps:
        prior = await _existing_receipt(session, invocation, step)
        if prior == "idempotency_conflict":
            await _fail_run(session, invocation, "idempotency_conflict")
            return ExecutionResult(
                status="FAILED", receipts=receipts, failure_code="idempotency_conflict"
            )
        if isinstance(prior, ToolReceiptResult):
            emit_event("receipt_reused", run_id=run_id, step_id=step.step_id)
            receipts.append(prior)
            continue
        result = await _execute_step(
            session,
            step_id=step.step_id,
            tool=step.tool,
            arguments=step.arguments.model_dump(mode="json"),
            invocation=invocation,
            cycle=cycle,
            database_url=settings.database_url,
            client_factory=client_factory,
            sleep=sleep,
        )
        if isinstance(result, str):
            await _fail_run(session, invocation, result)
            return ExecutionResult(status="FAILED", receipts=receipts, failure_code=result)
        receipts.append(result)
    return ExecutionResult(status="EXECUTING", receipts=receipts)


async def _existing_receipt(
    session: AsyncSession,
    invocation: ToolInvocation,
    step: PlanStep,
) -> ToolReceiptResult | Literal["idempotency_conflict"] | None:
    """Reuse only a receipt whose key, argument digest, and sandbox row still match."""
    step_id = step.step_id
    arguments = step.arguments.model_dump(mode="json")
    encoded = json.dumps(arguments, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    expected_hash = hashlib.sha256(encoded.encode("utf-8")).digest()
    receipt = await session.scalar(
        select(ToolReceipt).where(
            ToolReceipt.run_id == invocation.run_id,
            ToolReceipt.plan_version == invocation.plan_version,
            ToolReceipt.step_id == step_id,
        )
    )
    if receipt is None:
        return None
    expected_key = f"{invocation.run_id}:{invocation.plan_version}:{step_id}"
    if receipt.arguments_hash != expected_hash or receipt.idempotency_key != expected_key:
        return "idempotency_conflict"
    if receipt.record_table == "customers":
        target_exists = (
            await session.scalar(
                select(Customer.id).where(
                    Customer.id == receipt.record_id,
                    Customer.scope_id == invocation.scope_id,
                )
            )
        ) is not None
    elif receipt.record_table == "crm_records":
        target_exists = (
            await session.scalar(
                select(CrmRecord.id).where(
                    CrmRecord.id == receipt.record_id,
                    CrmRecord.scope_id == invocation.scope_id,
                )
            )
        ) is not None
    elif receipt.record_table == "email_outbox":
        target_exists = (
            await session.scalar(
                select(EmailOutbox.id).where(
                    EmailOutbox.id == receipt.record_id,
                    EmailOutbox.scope_id == invocation.scope_id,
                    EmailOutbox.status == "DRAFT",
                )
            )
        ) is not None
    elif receipt.record_table == "onboarding_tasks":
        target_exists = (
            await session.scalar(
                select(OnboardingTask.id).where(
                    OnboardingTask.id == receipt.record_id,
                    OnboardingTask.scope_id == invocation.scope_id,
                )
            )
            is not None
        )
    else:
        return "idempotency_conflict"
    if not target_exists:
        return "idempotency_conflict"
    return ToolReceiptResult(
        receipt_id=receipt.id,
        idempotency_key=receipt.idempotency_key,
        step_id=receipt.step_id,
        record_table=receipt.record_table,
        record_id=receipt.record_id,
    )


async def _claim_execution(
    session: AsyncSession,
    *,
    run_id: UUID,
    operator_session_id: UUID,
    approver_session_id: UUID,
    approver_user_id: UUID,
    plan_version: int,
    plan_hash: str,
    recovery: bool,
) -> tuple[ToolInvocation, ProposedPlan, int]:
    """Revalidate distinct active actors and atomically acquire a fenced lease."""
    run = await session.scalar(
        select(Run)
        .where(Run.id == run_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if (
        run is None
        or run.session_id != operator_session_id
        or not (
            run.status == "WAITING_APPROVAL"
            or (
                recovery
                and run.status in {"EXECUTING", "FAILED"}
                and (run.status != "FAILED" or run.failure_stage == "execute")
            )
        )
        or run.current_plan_version != plan_version
    ):
        raise ExecutionConflictError("The run is not awaiting this plan's execution")
    operator = await record_owner(session, operator_session_id, lock=True)
    approver = await _active_session(session, approver_session_id, "approver")
    if (
        operator is None
        or operator.scope_id is None
        or approver is None
        or approver.user_id != approver_user_id
        or operator.user_id == approver_user_id
    ):
        raise ExecutionConflictError("The required private actors are unavailable")
    plan = await session.scalar(
        select(RunPlan)
        .where(RunPlan.run_id == run_id, RunPlan.plan_version == plan_version)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    approval = await session.scalar(
        select(Approval)
        .where(
            Approval.run_id == run_id,
            Approval.plan_version == plan_version,
            Approval.decision == "APPROVED",
            Approval.simulated.is_(False),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if (
        plan is None
        or approval is None
        or plan.plan_hash != bytes.fromhex(plan_hash)
        or approval.plan_hash != plan.plan_hash
        or approval.actor_user_id != approver_user_id
    ):
        raise ExecutionConflictError("The exact human approval is unavailable")
    try:
        normalized = NormalizedRequest.model_validate(plan.normalized_request)
        proposed = ProposedPlan.model_validate(plan.plan_json)
        validate_plan_semantics(normalized, proposed)
    except ValueError as error:
        raise ExecutionConflictError("The approved plan is invalid") from error
    expected_hash = canonical_plan_hash(
        run_id=str(run_id),
        plan_version=plan_version,
        normalized_request=normalized.model_dump(mode="json"),
        plan=proposed.model_dump(mode="json"),
    )
    if (
        normalized.consent_confirmed is not True
        or plan.mode != run.mode
        or not hmac.compare_digest(plan.plan_hash.hex(), expected_hash)
    ):
        raise ExecutionConflictError("The approved plan failed its integrity check")

    claim = await session.scalar(
        select(ExecutionClaim)
        .where(ExecutionClaim.run_id == run_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    now = datetime.now(UTC)
    if claim is not None and claim.lease_expires_at > now:
        raise ExecutionConflictError("Another executor holds the active lease")
    prior_cycle = await session.scalar(
        select(func.max(StepAttempt.cycle)).where(
            StepAttempt.run_id == run_id,
            StepAttempt.plan_version == plan_version,
        )
    )
    cycle = int(prior_cycle or 0) + 1 if recovery else 1
    if recovery:
        started = list(
            await session.scalars(
                select(StepAttempt)
                .where(
                    StepAttempt.run_id == run_id,
                    StepAttempt.plan_version == plan_version,
                    StepAttempt.outcome == "STARTED",
                )
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        )
        committed_steps = set(
            await session.scalars(
                select(ToolReceipt.step_id).where(
                    ToolReceipt.run_id == run_id,
                    ToolReceipt.plan_version == plan_version,
                )
            )
        )
        for attempt in started:
            attempt.outcome = "SUCCEEDED" if attempt.step_id in committed_steps else "TIMED_OUT"
            attempt.error_code = (
                None if attempt.step_id in committed_steps else "executor_interrupted"
            )
            attempt.finished_at = now
    owner_token = secrets.token_urlsafe(32)
    fence = 1 if claim is None else claim.fencing_counter + 1
    if claim is None:
        claim = ExecutionClaim(
            run_id=run_id,
            owner_token_hash=hashlib.sha256(owner_token.encode("utf-8")).digest(),
            fencing_counter=fence,
            lease_expires_at=now + timedelta(seconds=LEASE_SECONDS),
        )
        session.add(claim)
    else:
        claim.owner_token_hash = hashlib.sha256(owner_token.encode("utf-8")).digest()
        claim.fencing_counter = fence
        claim.lease_expires_at = now + timedelta(seconds=LEASE_SECONDS)
    run.status = "EXECUTING"
    run.failure_stage = None
    run.failure_code = None
    session.add(
        AuditEvent(
            run_id=run_id,
            actor_session_id=operator_session_id,
            event_type="execution_claimed",
            metadata_json={
                "plan_version": plan_version,
                "fencing_counter": fence,
                "recovery": recovery,
            },
        )
    )
    await session.commit()

    return (
        ToolInvocation(
            run_id=run_id,
            plan_version=plan_version,
            plan_hash=plan_hash,
            scope_id=operator.scope_id,
            claim_token=owner_token,
            fencing_counter=fence,
        ),
        proposed,
        cycle,
    )


async def _execute_step(
    session: AsyncSession,
    *,
    step_id: str,
    tool: str,
    arguments: dict[str, object],
    invocation: ToolInvocation,
    cycle: int,
    database_url: str,
    client_factory: ToolClientFactory,
    sleep: SleepOperation,
) -> ToolReceiptResult | str:
    for attempt_number in range(1, MAX_TOOL_ATTEMPTS + 1):
        await _renew_lease(session, invocation)
        attempt = StepAttempt(
            run_id=invocation.run_id,
            plan_version=invocation.plan_version,
            step_id=step_id,
            cycle=cycle,
            attempt_number=attempt_number,
            outcome="STARTED",
        )
        session.add(attempt)
        await session.commit()
        emit_event(
            "step_started",
            run_id=invocation.run_id,
            step_id=step_id,
            cycle=cycle,
            attempt_number=attempt_number,
        )
        try:
            async with client_factory(database_url=database_url, invocation=invocation) as client:
                result = await client.call_tool(tool, arguments)
        except McpTransportError:
            await _finish_attempt(session, attempt, "TIMED_OUT", "tool_timeout")
            if attempt_number == MAX_TOOL_ATTEMPTS:
                return "tool_timeout"
            await sleep(_retry_delay(attempt_number))
            continue
        except McpToolCallError as error:
            outcome: Literal["FAILED", "TIMED_OUT"] = (
                "TIMED_OUT" if error.code == "tool_unavailable" else "FAILED"
            )
            await _finish_attempt(session, attempt, outcome, error.code)
            if error.code not in RETRYABLE_TOOL_ERRORS or attempt_number == MAX_TOOL_ATTEMPTS:
                return error.code
            await sleep(_retry_delay(attempt_number))
            continue
        except (TimeoutError, OSError):
            await _finish_attempt(session, attempt, "TIMED_OUT", "tool_timeout")
            if attempt_number == MAX_TOOL_ATTEMPTS:
                return "tool_timeout"
            await sleep(_retry_delay(attempt_number))
            continue
        # MCP commits the business row, receipt and this attempt's success atomically.
        await _complete_attempt_if_started(session, attempt)
        emit_event(
            "step_finished",
            run_id=invocation.run_id,
            step_id=step_id,
            status="SUCCEEDED",
            cycle=cycle,
            attempt_number=attempt_number,
        )
        return result
    return "tool_timeout"


async def _active_session(
    session: AsyncSession,
    session_id: UUID,
    role: Literal["operator", "approver"],
) -> UserSession | None:
    """Require the session and current server-side user role to remain active."""
    return await session.scalar(
        select(UserSession)
        .join(User, User.id == UserSession.user_id)
        .where(
            UserSession.id == session_id,
            UserSession.role == role,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > datetime.now(UTC),
            User.role == role,
            User.is_active.is_(True),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )


async def _renew_lease(session: AsyncSession, invocation: ToolInvocation) -> None:
    """Extend only the current unexpired claim and fencing generation."""
    claim = await session.scalar(
        select(ExecutionClaim)
        .where(ExecutionClaim.run_id == invocation.run_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    now = datetime.now(UTC)
    if (
        claim is None
        or claim.fencing_counter != invocation.fencing_counter
        or claim.lease_expires_at <= now
        or not hmac.compare_digest(
            claim.owner_token_hash,
            hashlib.sha256(invocation.claim_token.encode("utf-8")).digest(),
        )
    ):
        await session.rollback()
        raise ExecutionConflictError("The execution lease is no longer current")
    claim.lease_expires_at = now + timedelta(seconds=LEASE_SECONDS)
    await session.commit()


async def _finish_attempt(
    session: AsyncSession,
    attempt: StepAttempt,
    outcome: Literal["FAILED", "TIMED_OUT"],
    error_code: str,
) -> None:
    """Persist a sanitized tool outcome before any bounded retry."""
    current = await session.get(StepAttempt, attempt.id)
    if current is None:
        raise ExecutionConflictError("The execution attempt record is unavailable")
    current.outcome = outcome
    current.error_code = error_code[:64]
    current.finished_at = datetime.now(UTC)
    await session.commit()
    emit_event(
        "step_finished",
        run_id=attempt.run_id,
        step_id=attempt.step_id,
        status=outcome,
        error_code=error_code,
        attempt_number=attempt.attempt_number,
        cycle=attempt.cycle,
    )


async def _complete_attempt_if_started(session: AsyncSession, attempt: StepAttempt) -> None:
    """Close a retry attempt reconciled through an already committed receipt."""
    current = await session.get(StepAttempt, attempt.id)
    if current is not None and current.outcome == "STARTED":
        current.outcome = "SUCCEEDED"
        current.error_code = None
        current.finished_at = datetime.now(UTC)
        await session.commit()


async def _fail_run(session: AsyncSession, invocation: ToolInvocation, code: str) -> None:
    """Mark failure only while this execution generation still owns the run."""
    run = await session.scalar(
        select(Run)
        .where(Run.id == invocation.run_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    claim = await session.scalar(
        select(ExecutionClaim)
        .where(ExecutionClaim.run_id == invocation.run_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if (
        run is not None
        and run.status == "EXECUTING"
        and claim is not None
        and claim.fencing_counter == invocation.fencing_counter
        and hmac.compare_digest(
            claim.owner_token_hash,
            hashlib.sha256(invocation.claim_token.encode("utf-8")).digest(),
        )
    ):
        run.status = "FAILED"
        run.failure_stage = "execute"
        run.failure_code = code[:64]
        emit_event("execution_failed", run_id=invocation.run_id, error_code=code)
        claim.lease_expires_at = datetime.now(UTC)
        session.add(
            AuditEvent(
                run_id=run.id,
                actor_session_id=run.session_id,
                event_type="execution_failed",
                metadata_json={"failure_code": code[:64]},
            )
        )
    await session.commit()


def _retry_delay(attempt_number: int) -> float:
    """Return bounded exponential backoff with small jitter."""
    base_delay: float = float(min(0.2 * (2 ** (attempt_number - 1)), 1.0))
    jitter_value: int = int(uuid4().int % 101)
    jitter: float = float(jitter_value) / 1000.0
    delay: float = base_delay + jitter
    return float(delay)
