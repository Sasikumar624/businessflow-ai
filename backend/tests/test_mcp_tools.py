"""Isolated PostgreSQL tests for the private MCP stdio sandbox tools."""

import asyncio
import hashlib
import json
import logging
import os
import secrets
import subprocess
import sys
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from mcp import Client, StdioServerParameters
from sqlalchemy import delete, select

from app.agent.graph import canonical_plan_hash
from app.core.config import get_settings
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
from app.db.session import database
from app.mcp_tools.client import McpToolCallError, McpToolClient
from app.mcp_tools.contracts import ToolInvocation
from app.mcp_tools.execution import ToolExecutionDenied, execute_approved_step
from app.schemas.planning import CreateCustomerArguments, NormalizedRequest, UpsertCrmArguments
from app.services.execution import execute_approved_run
from app.services.verification import verify_and_report_run
from tests.conftest import run_db

BACKEND_ROOT = Path(__file__).resolve().parents[1]

COMPANY_NAME = "Synthetic MCP Example Ltd"
CONTACT_NAME = "Morgan Example"
CONTACT_EMAIL = "morgan@mcp-example.test"
EMAIL_SUBJECT = "Welcome to BusinessFlow"
EMAIL_BODY = "Hello Morgan, welcome to the synthetic sandbox."
REQUESTED_ACTIONS = ["create_customer", "upsert_crm", "draft_welcome_email"]


@dataclass(frozen=True)
class ExecutionFixture:
    """Opaque IDs needed to safely remove the one synthetic fixture set."""

    invocation: ToolInvocation
    scope_id: UUID
    run_id: UUID
    requester_session_id: UUID
    approver_session_id: UUID
    requester_user_id: UUID
    approver_user_id: UUID


def test_stdio_tools_execute_exact_approved_plan_and_save_draft_only() -> None:
    """The real stdio protocol commits three scoped effects and matching receipts."""
    fixture = run_db(_seed_execution_fixture(approved=True))
    try:
        payload: dict[str, object] = {
            key: str(value) for key, value in vars(fixture).items() if key != "invocation"
        }
        payload["invocation"] = fixture.invocation.model_dump(mode="json")
        captured = subprocess.run(
            [sys.executable, "-m", "tests.mcp_logging_worker"],
            input=json.dumps(payload),
            text=True,
            capture_output=True,
            timeout=60,
            check=False,
            env={
                **os.environ,
                "DATABASE_URL": "postgresql+psycopg://unused:unused@localhost/eval_guard",
            },
        )
        assert captured.returncode == 0, captured.stderr
        result = json.loads(captured.stdout)
        assert result == [
            "create_customer",
            "upsert_crm",
            "draft_welcome_email",
            "update_customer_profile",
            "apply_onboarding_task",
            1,
            1,
            1,
            3,
        ]
        events = [json.loads(line) for line in captured.stderr.splitlines() if line.startswith("{")]
        committed = [event for event in events if event.get("event") == "mcp_step_committed"]
        assert {event["step_id"] for event in committed} == set(REQUESTED_ACTIONS)
        assert all(event["run_id"] == str(fixture.run_id) for event in committed)
        assert CONTACT_EMAIL not in captured.stderr and EMAIL_BODY not in captured.stderr
        assert fixture.invocation.claim_token not in captured.stderr
    finally:
        run_db(_remove_execution_fixture(fixture))


def test_stdio_startup_lists_allowlisted_tools_without_business_writes(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A real stdio startup completes MCP discovery without invoking write tools."""
    fixture = run_db(_seed_execution_fixture(approved=True))
    application_logger = logging.getLogger("app")
    application_logger.addHandler(caplog.handler)
    try:
        names = run_db(_list_available_tools(fixture))
        assert set(names) == {
            "create_customer",
            "upsert_crm",
            "draft_welcome_email",
            "update_customer_profile",
            "apply_onboarding_task",
        }
        assert run_db(_sandbox_counts(fixture)) == (0, 0, 0)
        assert "MCP server shutdown issue" not in caplog.text
        assert "MCP shutdown failed" not in caplog.text
    finally:
        application_logger.removeHandler(caplog.handler)
        run_db(_remove_execution_fixture(fixture))


def test_approved_run_executes_in_order_with_durable_attempts_and_claim() -> None:
    """The coordinator claims an approved run and uses real MCP for all plan steps."""
    fixture = run_db(
        _seed_execution_fixture(approved=True, with_claim=False, run_status="WAITING_APPROVAL")
    )
    try:
        result = run_db(_execute_fixture(fixture))
        assert result == ("EXECUTING", 3, 3, ("SUCCEEDED", "SUCCEEDED", "SUCCEEDED"))
    finally:
        run_db(_remove_execution_fixture(fixture))


def test_crash_after_committed_customer_resumes_from_receipt_without_duplicate() -> None:
    """A restarted executor reuses the first committed receipt under a new fence."""
    fixture = run_db(
        _seed_execution_fixture(approved=True, with_claim=False, run_status="WAITING_APPROVAL")
    )
    created_clients = 0

    class CrashClient(McpToolClient):
        async def __aenter__(self) -> "CrashClient":
            raise RuntimeError("simulated process exit")

    def client_factory(*, database_url: str, invocation: ToolInvocation) -> McpToolClient:
        nonlocal created_clients
        created_clients += 1
        if created_clients == 2:
            return CrashClient(database_url=database_url, invocation=invocation)
        return McpToolClient(database_url=database_url, invocation=invocation)

    try:
        with pytest.raises(RuntimeError, match="simulated process exit"):
            run_db(_execute_fixture_with_factory(fixture, client_factory))
        run_db(_assert_partial_customer_report(fixture))
        run_db(_expire_fixture_lease(fixture))
        report = run_db(_recover_and_verify_fixture(fixture))
        assert report == ("COMPLETED", 1, 1, 1, "SUCCEEDED", 2, True, True)
    finally:
        run_db(_remove_execution_fixture(fixture))


async def _assert_partial_customer_report(fixture: ExecutionFixture) -> None:
    """A crash after customer commit must not hide that verified partial effect."""
    async with database.session_factory() as session:
        report = await verify_and_report_run(
            session,
            run_id=fixture.run_id,
            actor_session_id=fixture.approver_session_id,
            finalize=False,
        )
        assert not report.verification_passed
        assert report.customers_created == 1
        assert report.crm_records_written == report.email_drafts_created == 0
        assert [step["state"] for step in report.steps] == ["SUCCEEDED", "IN_PROGRESS", "PENDING"]
        receipt = report.steps[0]["receipt"]
        assert isinstance(receipt, dict) and receipt["verified"] is True
        customer = await session.get(Customer, receipt["record_id"])
        assert customer is not None
        customer.contact_name = "Mismatched synthetic contact"
        await session.flush()
        mismatched = await verify_and_report_run(
            session,
            run_id=fixture.run_id,
            actor_session_id=fixture.approver_session_id,
            finalize=False,
        )
        assert mismatched.customers_created == 0
        assert mismatched.steps[0]["state"] == "FAILED"
        await session.rollback()


def test_failed_crm_keeps_customer_verified_and_recovery_reuses_receipt() -> None:
    fixture = run_db(
        _seed_execution_fixture(approved=True, with_claim=False, run_status="WAITING_APPROVAL")
    )

    class DeniedCrmClient(McpToolClient):
        async def call_tool(self, name: str, arguments: dict[str, str]):
            if name == "upsert_crm":
                raise McpToolCallError("plan_arguments_mismatch")
            return await super().call_tool(name, arguments)

    async def assert_failure() -> None:
        async with database.session_factory() as session:
            report = await verify_and_report_run(
                session,
                run_id=fixture.run_id,
                actor_session_id=fixture.approver_session_id,
                finalize=False,
            )
            assert report.status == "FAILED" and not report.verification_passed
            assert report.customers_created == 1 and report.crm_records_written == 0
            assert [step["state"] for step in report.steps] == ["SUCCEEDED", "FAILED", "PENDING"]
            assert report.steps[0]["receipt"]["verified"] is True

    try:
        run_db(_execute_fixture_with_factory(fixture, DeniedCrmClient))
        run_db(assert_failure())
        run_db(_expire_fixture_lease(fixture))
        report = run_db(_recover_and_verify_fixture(fixture))
        assert report[:4] == ("COMPLETED", 1, 1, 1)
    finally:
        run_db(_remove_execution_fixture(fixture))


def test_transient_tool_failure_stops_after_three_durable_attempts() -> None:
    """The coordinator retries only transient errors and persists its hard cap."""
    fixture = run_db(
        _seed_execution_fixture(approved=True, with_claim=False, run_status="WAITING_APPROVAL")
    )

    class UnavailableClient(McpToolClient):
        async def __aenter__(self) -> "UnavailableClient":
            return self

        async def __aexit__(self, exc_type: object, exc: object, traceback: object) -> None:
            del exc_type, exc, traceback

        async def call_tool(self, name: str, arguments: dict[str, str]):
            del name, arguments
            raise McpToolCallError("tool_unavailable")

    async def no_sleep(_: float) -> None:
        return None

    try:
        result, counts, status = run_db(
            _execute_unavailable_fixture(fixture, UnavailableClient, no_sleep)
        )
        assert result == ("FAILED", "tool_unavailable", 3, ("TIMED_OUT",) * 3)
        assert counts == (0, 0, 3)
        assert status == "FAILED"
    finally:
        run_db(_remove_execution_fixture(fixture))


def test_stdio_tool_denies_missing_approval_without_business_writes() -> None:
    """The server rejects a valid claim when no exact-plan human approval exists."""
    fixture = run_db(_seed_execution_fixture(approved=False))
    try:
        code = run_db(_call_without_approval(fixture))
        assert code == "execution_not_authorized"
    finally:
        run_db(_remove_execution_fixture(fixture))


def test_approved_plan_without_execution_claim_is_denied_without_writes() -> None:
    """A valid approval alone cannot bypass the current execution claim check."""
    fixture = run_db(_seed_execution_fixture(approved=True, with_claim=False))
    try:
        code = run_db(_call_without_claim(fixture))
        assert code == "execution_not_authorized"
        assert run_db(_sandbox_counts(fixture)) == (0, 0, 0)
    finally:
        run_db(_remove_execution_fixture(fixture))


def test_stdio_repeated_identical_call_returns_original_receipt() -> None:
    """A repeated tool call returns its committed receipt without a second effect."""
    fixture = run_db(_seed_execution_fixture(approved=True))
    try:
        result = run_db(_call_customer_twice(fixture))
        assert result[0] is True
        assert result[1:] == (1, 1, 1)
    finally:
        run_db(_remove_execution_fixture(fixture))


def test_stdio_changed_arguments_for_same_step_are_rejected() -> None:
    """A conflicting retry cannot vary arguments from the approved immutable plan."""
    fixture = run_db(_seed_execution_fixture(approved=True))
    try:
        code = run_db(_call_changed_customer_arguments(fixture))
        assert code == "plan_arguments_mismatch"
    finally:
        run_db(_remove_execution_fixture(fixture))


def test_stdio_concurrent_identical_calls_commit_one_effect() -> None:
    """Concurrent calls serialize on PostgreSQL and return the same receipt."""
    fixture = run_db(_seed_execution_fixture(approved=True))
    try:
        result = run_db(_call_customer_concurrently(fixture))
        assert result[0] is True
        assert result[1:] == (1, 1, 1)
    finally:
        run_db(_remove_execution_fixture(fixture))


def test_stdio_unknown_protocol_tool_is_denied_without_writes() -> None:
    """An unregistered MCP tool name returns an error and creates no sandbox rows."""
    fixture = run_db(_seed_execution_fixture(approved=True))
    try:
        assert run_db(_call_unknown_tool(fixture)) is True
        counts = run_db(_sandbox_counts(fixture))
        assert counts == (0, 0, 0)
    finally:
        run_db(_remove_execution_fixture(fixture))


async def _seed_execution_fixture(
    *,
    approved: bool,
    with_claim: bool = True,
    run_status: str = "EXECUTING",
) -> ExecutionFixture:
    """Seed an isolated private requester, approver, executing run, plan and claim."""
    scope_id = uuid4()
    run_id = uuid4()
    requester_user_id = uuid4()
    approver_user_id = uuid4()
    requester_session_id = uuid4()
    approver_session_id = uuid4()
    claim_token = secrets.token_urlsafe(32)
    request = NormalizedRequest(
        company_name=COMPANY_NAME,
        contact_name=CONTACT_NAME,
        contact_email=CONTACT_EMAIL,
        consent_confirmed=True,
        requested_actions=REQUESTED_ACTIONS,
    )
    plan_json: dict[str, object] = {
        "steps": [
            {
                "step_id": "create_customer",
                "tool": "create_customer",
                "arguments": {
                    "company_name": COMPANY_NAME,
                    "contact_name": CONTACT_NAME,
                    "contact_email": CONTACT_EMAIL,
                },
            },
            {
                "step_id": "upsert_crm",
                "tool": "upsert_crm",
                "arguments": {"contact_email": CONTACT_EMAIL},
            },
            {
                "step_id": "draft_welcome_email",
                "tool": "draft_welcome_email",
                "arguments": {
                    "contact_email": CONTACT_EMAIL,
                    "subject": EMAIL_SUBJECT,
                    "body": EMAIL_BODY,
                },
            },
        ]
    }
    normalized_json = request.model_dump(mode="json")
    plan_hash = canonical_plan_hash(
        run_id=str(run_id),
        plan_version=1,
        normalized_request=normalized_json,
        plan=plan_json,
    )
    async with database.session_factory() as session, session.begin():
        requester = User(
            id=requester_user_id,
            username=f"operator-{requester_user_id.hex[:12]}",
            password_hash="synthetic-test-hash",
            role="operator",
        )
        approver = User(
            id=approver_user_id,
            username=f"approver-{approver_user_id.hex[:12]}",
            password_hash="synthetic-test-hash",
            role="approver",
        )
        session.add_all([requester, approver])
        session.add_all(
            [
                UserSession(
                    id=requester_session_id,
                    token_hash=hashlib.sha256(uuid4().bytes).digest(),
                    user_id=requester_user_id,
                    role="operator",
                    scope_id=scope_id,
                    mode="replay",
                    expires_at=datetime.now(UTC) + timedelta(hours=1),
                ),
                UserSession(
                    id=approver_session_id,
                    token_hash=hashlib.sha256(uuid4().bytes).digest(),
                    user_id=approver_user_id,
                    role="approver",
                    scope_id=scope_id,
                    mode="replay",
                    expires_at=datetime.now(UTC) + timedelta(hours=1),
                ),
            ]
        )
        session.add(
            Run(
                id=run_id,
                session_id=requester_session_id,
                status=run_status,
                mode="replay",
                current_plan_version=1,
            )
        )
        await session.flush()
        session.add(
            RunPlan(
                run_id=run_id,
                plan_version=1,
                normalized_request=normalized_json,
                plan_json=plan_json,
                plan_hash=bytes.fromhex(plan_hash),
                mode="replay",
                model="synthetic-fixture",
                prompt_version="planner-test-v1",
            )
        )
        await session.flush()
        if approved:
            session.add(
                Approval(
                    run_id=run_id,
                    plan_version=1,
                    plan_hash=bytes.fromhex(plan_hash),
                    decision="APPROVED",
                    actor_session_id=approver_session_id,
                    actor_user_id=approver_user_id,
                    simulated=False,
                )
            )
        if with_claim:
            session.add(
                ExecutionClaim(
                    run_id=run_id,
                    owner_token_hash=hashlib.sha256(claim_token.encode("utf-8")).digest(),
                    fencing_counter=1,
                    lease_expires_at=datetime.now(UTC) + timedelta(minutes=5),
                )
            )
    return ExecutionFixture(
        invocation=ToolInvocation(
            run_id=run_id,
            plan_version=1,
            plan_hash=plan_hash,
            scope_id=scope_id,
            claim_token=claim_token,
            fencing_counter=1,
        ),
        scope_id=scope_id,
        run_id=run_id,
        requester_session_id=requester_session_id,
        approver_session_id=approver_session_id,
        requester_user_id=requester_user_id,
        approver_user_id=approver_user_id,
    )


async def _execute_fixture(fixture: ExecutionFixture) -> tuple[str, int, int, tuple[str, ...]]:
    """Execute one authorized fixture through the coordinator and real stdio server."""
    async with database.session_factory() as session:
        result = await execute_approved_run(
            session,
            run_id=fixture.run_id,
            operator_session_id=fixture.requester_session_id,
            approver_session_id=fixture.approver_session_id,
            approver_user_id=fixture.approver_user_id,
            plan_version=1,
            plan_hash=fixture.invocation.plan_hash,
        )
        attempts = list(
            await session.scalars(
                select(StepAttempt)
                .where(StepAttempt.run_id == fixture.run_id)
                .order_by(StepAttempt.step_id)
            )
        )
        receipts = list(
            await session.scalars(select(ToolReceipt).where(ToolReceipt.run_id == fixture.run_id))
        )
        run = await session.get(Run, fixture.run_id)
        assert run is not None
        return (
            result.status,
            len(receipts),
            len(attempts),
            tuple(attempt.outcome for attempt in attempts),
        )


async def _execute_fixture_with_factory(
    fixture: ExecutionFixture,
    client_factory: object,
) -> None:
    """Run with a test-only client factory to inject a process crash."""
    async with database.session_factory() as session:
        await execute_approved_run(
            session,
            run_id=fixture.run_id,
            operator_session_id=fixture.requester_session_id,
            approver_session_id=fixture.approver_session_id,
            approver_user_id=fixture.approver_user_id,
            plan_version=1,
            plan_hash=fixture.invocation.plan_hash,
            client_factory=client_factory,  # type: ignore[arg-type]
        )


async def _execute_unavailable_fixture(
    fixture: ExecutionFixture,
    client_factory: type[McpToolClient],
    sleep: object,
) -> tuple[tuple[str, str | None, int, tuple[str, ...]], tuple[int, int, int], str]:
    """Drive repeated transient MCP errors through the bounded retry path."""
    async with database.session_factory() as session:
        result = await execute_approved_run(
            session,
            run_id=fixture.run_id,
            operator_session_id=fixture.requester_session_id,
            approver_session_id=fixture.approver_session_id,
            approver_user_id=fixture.approver_user_id,
            plan_version=1,
            plan_hash=fixture.invocation.plan_hash,
            client_factory=client_factory,
            sleep=sleep,  # type: ignore[arg-type]
        )
        attempts = list(
            await session.scalars(select(StepAttempt).where(StepAttempt.run_id == fixture.run_id))
        )
        run = await session.get(Run, fixture.run_id)
        assert run is not None
        return (
            (result.status, result.failure_code, len(attempts), tuple(a.outcome for a in attempts)),
            await _sandbox_counts(fixture),
            run.status,
        )


async def _expire_fixture_lease(fixture: ExecutionFixture) -> None:
    """Expire only the unique synthetic fixture's claim to model process loss."""
    async with database.session_factory() as session, session.begin():
        claim = await session.get(ExecutionClaim, fixture.run_id)
        assert claim is not None
        claim.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)


async def _recover_and_verify_fixture(
    fixture: ExecutionFixture,
) -> tuple[str, int, int, int, str, int, bool, bool]:
    """Resume the same approved plan, reusing receipts and checking actual rows."""
    async with database.session_factory() as session:
        await execute_approved_run(
            session,
            run_id=fixture.run_id,
            operator_session_id=fixture.requester_session_id,
            approver_session_id=fixture.approver_session_id,
            approver_user_id=fixture.approver_user_id,
            plan_version=1,
            plan_hash=fixture.invocation.plan_hash,
            recovery=True,
        )
        stale_worker_denied = False
        try:
            await execute_approved_step(
                session,
                invocation=fixture.invocation,
                tool="upsert_crm",
                arguments=UpsertCrmArguments(contact_email=CONTACT_EMAIL),
            )
        except ToolExecutionDenied as error:
            stale_worker_denied = error.code == "execution_not_authorized"
        report = await verify_and_report_run(
            session,
            run_id=fixture.run_id,
            actor_session_id=fixture.approver_session_id,
        )
        assert report.verification_passed is True
        assert [step["state"] for step in report.steps] == [
            "SUCCEEDED",
            "SUCCEEDED",
            "SUCCEEDED",
        ]
        assert all(
            isinstance(step["receipt"], dict) and step["receipt"]["verified"] is True
            for step in report.steps
        )
        first_attempt = await session.scalar(
            select(StepAttempt).where(
                StepAttempt.run_id == fixture.run_id,
                StepAttempt.step_id == "create_customer",
                StepAttempt.cycle == 1,
            )
        )
        claim = await session.get(ExecutionClaim, fixture.run_id)
        recovery_event = await session.scalar(
            select(AuditEvent).where(
                AuditEvent.run_id == fixture.run_id,
                AuditEvent.event_type == "verification_passed",
            )
        )
        assert first_attempt is not None and claim is not None
        return (
            report.status,
            report.customers_created,
            report.crm_records_written,
            report.email_drafts_created,
            first_attempt.outcome,
            claim.fencing_counter,
            recovery_event is not None,
            stale_worker_denied,
        )


async def _call_three_tools(fixture: ExecutionFixture) -> tuple[str, str, str, int, int, int, int]:
    """Run three SDK calls over one actual MCP subprocess and inspect committed rows."""
    database_url = get_settings().database_url
    if database_url is None:
        raise AssertionError("The isolated test database URL is not configured")
    async with McpToolClient(database_url=database_url, invocation=fixture.invocation) as client:
        names = await client.list_tools()
        customer_receipt = await client.call_tool(
            "create_customer",
            {
                "company_name": COMPANY_NAME,
                "contact_name": CONTACT_NAME,
                "contact_email": CONTACT_EMAIL,
            },
        )
        crm_receipt = await client.call_tool("upsert_crm", {"contact_email": CONTACT_EMAIL})
        draft_receipt = await client.call_tool(
            "draft_welcome_email",
            {
                "contact_email": CONTACT_EMAIL,
                "subject": EMAIL_SUBJECT,
                "body": EMAIL_BODY,
            },
        )

    async with database.session_factory() as session:
        customer = await session.get(Customer, customer_receipt.record_id)
        crm = await session.get(CrmRecord, crm_receipt.record_id)
        draft = await session.get(EmailOutbox, draft_receipt.record_id)
        receipts = list(
            await session.scalars(select(ToolReceipt).where(ToolReceipt.run_id == fixture.run_id))
        )
        attempts = list(
            await session.scalars(select(StepAttempt).where(StepAttempt.run_id == fixture.run_id))
        )
        assert customer is not None and customer.contact_email == CONTACT_EMAIL
        assert crm is not None and crm.customer_id == customer.id
        assert draft is not None and draft.status == "DRAFT" and draft.body == EMAIL_BODY
        assert {receipt.record_table for receipt in receipts} == {
            "customers",
            "crm_records",
            "email_outbox",
        }
        assert len(attempts) == 3 and all(item.outcome == "SUCCEEDED" for item in attempts)
        return (
            *names,
            int(customer is not None),
            int(crm is not None),
            int(draft is not None),
            len(receipts),
        )


async def _call_without_approval(fixture: ExecutionFixture) -> str:
    """Attempt the first approved-plan action without a matching approval row."""
    database_url = get_settings().database_url
    if database_url is None:
        raise AssertionError("The isolated test database URL is not configured")
    async with McpToolClient(database_url=database_url, invocation=fixture.invocation) as client:
        with pytest.raises(McpToolCallError) as error:
            await client.call_tool(
                "create_customer",
                {
                    "company_name": COMPANY_NAME,
                    "contact_name": CONTACT_NAME,
                    "contact_email": CONTACT_EMAIL,
                },
            )
    async with database.session_factory() as session:
        customer_count = await session.scalar(
            select(Customer.id).where(Customer.scope_id == fixture.scope_id)
        )
        receipt_count = await session.scalar(
            select(ToolReceipt.id).where(ToolReceipt.run_id == fixture.run_id)
        )
        attempt_count = await session.scalar(
            select(StepAttempt.id).where(StepAttempt.run_id == fixture.run_id)
        )
    assert customer_count is None and receipt_count is None and attempt_count is None
    return error.value.code


async def _call_without_claim(fixture: ExecutionFixture) -> str:
    """Call the actual typed MCP policy service with approval but no lease row."""
    async with database.session_factory() as session:
        try:
            await execute_approved_step(
                session,
                invocation=fixture.invocation,
                tool="create_customer",
                arguments=CreateCustomerArguments(
                    company_name=COMPANY_NAME,
                    contact_name=CONTACT_NAME,
                    contact_email=CONTACT_EMAIL,
                ),
            )
        except ToolExecutionDenied as error:
            return error.code
    raise AssertionError("The MCP policy service accepted a call without an execution claim")


async def _call_customer_twice(fixture: ExecutionFixture) -> tuple[bool, int, int, int]:
    """Repeat one exact invocation and check the effect, receipt and attempt counts."""
    database_url = get_settings().database_url
    if database_url is None:
        raise AssertionError("The isolated test database URL is not configured")
    arguments = {
        "company_name": COMPANY_NAME,
        "contact_name": CONTACT_NAME,
        "contact_email": CONTACT_EMAIL,
    }
    async with McpToolClient(database_url=database_url, invocation=fixture.invocation) as client:
        first = await client.call_tool("create_customer", arguments)
        second = await client.call_tool("create_customer", arguments)
    return (first == second, *await _customer_effect_counts(fixture))


async def _list_available_tools(fixture: ExecutionFixture) -> tuple[str, ...]:
    """Open the private child, complete protocol startup, and list tools only."""
    database_url = get_settings().database_url
    if database_url is None:
        raise AssertionError("The isolated test database URL is not configured")
    async with McpToolClient(database_url=database_url, invocation=fixture.invocation) as client:
        return await client.list_tools()


async def _call_customer_concurrently(fixture: ExecutionFixture) -> tuple[bool, int, int, int]:
    """Submit the same first step concurrently through one real MCP session."""
    database_url = get_settings().database_url
    if database_url is None:
        raise AssertionError("The isolated test database URL is not configured")
    arguments = {
        "company_name": COMPANY_NAME,
        "contact_name": CONTACT_NAME,
        "contact_email": CONTACT_EMAIL,
    }
    async with McpToolClient(database_url=database_url, invocation=fixture.invocation) as client:
        first, second = await asyncio.gather(
            client.call_tool("create_customer", arguments),
            client.call_tool("create_customer", arguments),
        )
    return (first == second, *await _customer_effect_counts(fixture))


async def _call_changed_customer_arguments(fixture: ExecutionFixture) -> str:
    """Attempt the same approved step with a changed company name."""
    database_url = get_settings().database_url
    if database_url is None:
        raise AssertionError("The isolated test database URL is not configured")
    async with McpToolClient(database_url=database_url, invocation=fixture.invocation) as client:
        with pytest.raises(McpToolCallError) as error:
            await client.call_tool(
                "create_customer",
                {
                    "company_name": "Changed Synthetic Ltd",
                    "contact_name": CONTACT_NAME,
                    "contact_email": CONTACT_EMAIL,
                },
            )
    assert await _sandbox_counts(fixture) == (0, 0, 0)
    return error.value.code


async def _call_unknown_tool(fixture: ExecutionFixture) -> bool:
    """Use the official protocol client directly to request an unregistered name."""
    database_url = get_settings().database_url
    if database_url is None:
        raise AssertionError("The isolated test database URL is not configured")
    parameters = StdioServerParameters(
        command=sys.executable,
        args=["-m", "app.mcp_tools.server"],
        cwd=BACKEND_ROOT,
        env={
            "DATABASE_URL": database_url,
            "BUSINESSFLOW_MCP_INVOCATION": fixture.invocation.model_dump_json(),
        },
    )
    return await asyncio.to_thread(_run_unknown_tool_client, parameters)


def _run_unknown_tool_client(parameters: StdioServerParameters) -> bool:
    """Run subprocess protocol I/O on a Proactor loop on Windows."""

    async def invoke() -> bool:
        async with Client(parameters) as client:
            result = await client.call_tool("delete_customer", {"contact_email": CONTACT_EMAIL})
        return result.is_error

    if sys.platform == "win32":
        return asyncio.run(invoke(), loop_factory=asyncio.ProactorEventLoop)
    return asyncio.run(invoke())


async def _customer_effect_counts(fixture: ExecutionFixture) -> tuple[int, int, int]:
    """Count this fixture's sandbox row, receipt and attempt after a repeated call."""
    async with database.session_factory() as session:
        customer_count = len(
            list(
                await session.scalars(select(Customer).where(Customer.scope_id == fixture.scope_id))
            )
        )
        receipt_count = len(
            list(
                await session.scalars(
                    select(ToolReceipt).where(ToolReceipt.run_id == fixture.run_id)
                )
            )
        )
        attempt_count = len(
            list(
                await session.scalars(
                    select(StepAttempt).where(StepAttempt.run_id == fixture.run_id)
                )
            )
        )
    return customer_count, receipt_count, attempt_count


async def _sandbox_counts(fixture: ExecutionFixture) -> tuple[int, int, int]:
    """Count customer, receipt and attempt rows for one synthetic fixture."""
    return await _customer_effect_counts(fixture)


async def _remove_execution_fixture(fixture: ExecutionFixture) -> None:
    """Delete only this test's synthetic records after the integration assertion."""
    async with database.session_factory() as session, session.begin():
        await session.execute(delete(ToolReceipt).where(ToolReceipt.run_id == fixture.run_id))
        await session.execute(delete(AuditEvent).where(AuditEvent.run_id == fixture.run_id))
        await session.execute(delete(StepAttempt).where(StepAttempt.run_id == fixture.run_id))
        await session.execute(delete(EmailOutbox).where(EmailOutbox.run_id == fixture.run_id))
        await session.execute(delete(CrmRecord).where(CrmRecord.scope_id == fixture.scope_id))
        await session.execute(delete(Customer).where(Customer.scope_id == fixture.scope_id))
        await session.execute(delete(Approval).where(Approval.run_id == fixture.run_id))
        await session.execute(delete(ExecutionClaim).where(ExecutionClaim.run_id == fixture.run_id))
        await session.execute(delete(RunPlan).where(RunPlan.run_id == fixture.run_id))
        await session.execute(delete(Run).where(Run.id == fixture.run_id))
        await session.execute(
            delete(UserSession).where(
                UserSession.id.in_([fixture.requester_session_id, fixture.approver_session_id])
            )
        )
        await session.execute(
            delete(User).where(User.id.in_([fixture.requester_user_id, fixture.approver_user_id]))
        )
