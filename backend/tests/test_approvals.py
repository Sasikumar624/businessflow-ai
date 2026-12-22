"""Exact-plan approval API tests against the isolated PostgreSQL database."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from pwdlib import PasswordHash
from sqlalchemy import delete, func, select

from app.agent.graph import canonical_plan_hash
from app.api.routers import auth as auth_router
from app.core.security import create_session_token, hash_session_token
from app.db.models import Approval, AuditEvent, Run, RunPlan, User, UserSession
from app.db.session import database
from tests.conftest import TEST_ORIGIN, run_db

PASSWORD_HASH = PasswordHash.recommended()
SYNTHETIC_PASSWORD = "Synthetic-Approval-Password-2026"
PLAN = json.loads(Path("app/fixtures/acme_onboarding.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def reset_auth_rate_limiters() -> None:
    """Prevent one test's shared loopback IP bucket from leaking into another test."""
    auth_router.LOGIN_LIMITER._buckets.clear()
    auth_router.DEMO_LIMITER._buckets.clear()


def seed_pending_run() -> tuple[UUID, str, str]:
    """Create isolated synthetic requester and approver principals with one pending plan."""
    suffix = uuid4().hex[:12]
    raw_token = create_session_token()
    owner_user_name = f"approval-owner-{suffix}"
    approver_user_name = f"approval-approver-{suffix}"

    async def seed() -> UUID:
        async with database.session_factory() as db:
            owner_user = User(
                username=owner_user_name,
                role="operator",
                password_hash=PASSWORD_HASH.hash(SYNTHETIC_PASSWORD),
            )
            approver_user = User(
                username=approver_user_name,
                role="approver",
                password_hash=PASSWORD_HASH.hash(SYNTHETIC_PASSWORD),
            )
            db.add_all([owner_user, approver_user])
            await db.flush()
            owner = UserSession(
                token_hash=hash_session_token(raw_token),
                user_id=owner_user.id,
                role="operator",
                scope_id=uuid4(),
                mode="replay",
                expires_at=datetime.now(UTC) + timedelta(hours=1),
            )
            db.add(owner)
            await db.flush()
            run = Run(
                session_id=owner.id,
                mode="replay",
                status="WAITING_APPROVAL",
                current_plan_version=1,
            )
            db.add(run)
            await db.flush()
            request = PLAN["request"]
            plan = PLAN["plan"]
            digest = canonical_plan_hash(
                run_id=str(run.id), plan_version=1, normalized_request=request, plan=plan
            )
            db.add(
                RunPlan(
                    run_id=run.id,
                    plan_version=1,
                    normalized_request=request,
                    plan_json=plan,
                    plan_hash=bytes.fromhex(digest),
                    mode="replay",
                    model="recorded-fixture",
                    prompt_version="planner_v1",
                )
            )
            await db.commit()
            return run.id

    run_id = run_db(seed())
    return run_id, owner_user_name, approver_user_name


def cleanup_run(run_id: UUID, usernames: tuple[str, ...]) -> None:
    async def clean() -> None:
        async with database.session_factory() as db:
            run = await db.scalar(select(Run).where(Run.id == run_id))
            if run is not None:
                await db.execute(delete(Approval).where(Approval.run_id == run_id))
                await db.execute(delete(AuditEvent).where(AuditEvent.run_id == run_id))
                await db.execute(delete(RunPlan).where(RunPlan.run_id == run_id))
                await db.execute(delete(Run).where(Run.id == run_id))
                users = list(await db.scalars(select(User).where(User.username.in_(usernames))))
                user_ids = [user.id for user in users]
                await db.execute(delete(UserSession).where(UserSession.id == run.session_id))
                await db.execute(delete(UserSession).where(UserSession.user_id.in_(user_ids)))
                await db.execute(delete(User).where(User.id.in_(user_ids)))
            await db.commit()

    run_db(clean())


def login(client: TestClient, username: str) -> str:
    response = client.post(
        "/api/v1/auth/login",
        headers={"Origin": TEST_ORIGIN},
        json={"username": username, "password": SYNTHETIC_PASSWORD},
    )
    assert response.status_code == 200
    return response.json()["csrf_token"]


def test_approver_previews_exact_plan_and_stale_hash_is_conflict(client: TestClient) -> None:
    run_id, owner_name, approver_name = seed_pending_run()
    try:
        csrf = login(client, approver_name)
        preview = client.get(f"/api/v1/runs/{run_id}/plan")
        assert preview.status_code == 200
        plan = preview.json()
        assert plan["plan_version"] == 1
        assert plan["plan"]["steps"] == PLAN["plan"]["steps"]

        stale = client.post(
            f"/api/v1/runs/{run_id}/approve",
            headers={"Origin": TEST_ORIGIN, "X-CSRF-Token": csrf},
            json={"plan_version": 1, "plan_hash": "0" * 64},
        )
        assert stale.status_code == 409
        assert stale.json()["error"]["code"] == "stale_plan"
    finally:
        cleanup_run(run_id, (owner_name, approver_name))


def test_completed_plan_remains_readable_but_cannot_be_approved_again(client: TestClient) -> None:
    run_id, owner_name, approver_name = seed_pending_run()
    try:
        csrf = login(client, approver_name)
        path = f"/api/v1/runs/{run_id}"
        original = client.get(f"{path}/plan").json()

        async def mark_completed() -> None:
            async with database.session_factory() as db:
                run = await db.get(Run, run_id)
                assert run is not None
                run.status = "COMPLETED"
                await db.commit()

        run_db(mark_completed())
        saved = client.get(f"{path}/plan")
        assert saved.status_code == 200
        assert saved.json() == original
        binding = {"plan_version": original["plan_version"], "plan_hash": original["plan_hash"]}
        headers = {"Origin": TEST_ORIGIN, "X-CSRF-Token": csrf}
        assert client.post(f"{path}/approve", headers=headers, json=binding).status_code == 409
        assert client.post(f"{path}/reject", headers=headers, json=binding).status_code == 409
        assert client.get(f"{path}/plan").json() == original

        outsider = TestClient(client.app)
        outsider.post("/api/v1/auth/demo", headers={"Origin": TEST_ORIGIN})
        assert outsider.get(f"{path}/plan").status_code == 404
    finally:
        cleanup_run(run_id, (owner_name, approver_name))


def test_signed_out_operator_retains_durable_account_ownership(client: TestClient) -> None:
    run_id, owner_name, approver_name = seed_pending_run()
    try:
        csrf = login(client, approver_name)
        path = f"/api/v1/runs/{run_id}"
        preview = client.get(f"{path}/plan").json()
        assert preview["owner_session_active"] is True

        async def end_operator_session() -> None:
            async with database.session_factory() as db:
                run = await db.get(Run, run_id)
                assert run is not None
                owner = await db.get(UserSession, run.session_id)
                assert owner is not None
                owner.revoked_at = datetime.now(UTC)
                await db.commit()

        run_db(end_operator_session())
        assert client.get(f"{path}/plan").json()["owner_session_active"] is True
        binding = {"plan_version": preview["plan_version"], "plan_hash": preview["plan_hash"]}
        headers = {"Origin": TEST_ORIGIN, "X-CSRF-Token": csrf}
        response = client.post(f"{path}/approve", headers=headers, json=binding)
        assert response.status_code == 200
        assert response.json()["decision"] == "APPROVED"
    finally:
        cleanup_run(run_id, (owner_name, approver_name))


def test_valid_approval_is_durable_but_does_not_execute(client: TestClient) -> None:
    run_id, owner_name, approver_name = seed_pending_run()
    try:
        csrf = login(client, approver_name)
        preview = client.get(f"/api/v1/runs/{run_id}/plan").json()
        approved = client.post(
            f"/api/v1/runs/{run_id}/approve",
            headers={"Origin": TEST_ORIGIN, "X-CSRF-Token": csrf},
            json={"plan_version": 1, "plan_hash": preview["plan_hash"]},
        )
        assert approved.status_code == 200
        assert approved.json()["decision"] == "APPROVED"
        assert approved.json()["simulated"] is False
        report = client.get(f"/api/v1/runs/{run_id}/report")
        assert report.status_code == 200
        assert report.json()["status"] == "WAITING_APPROVAL"
        assert report.json()["verification_passed"] is False
        assert report.json()["plan_version"] == 1
        assert report.json()["plan_hash"] == preview["plan_hash"]
        assert report.json()["resume_eligible"] is False
        assert [step["state"] for step in report.json()["steps"]] == [
            "PENDING",
            "PENDING",
            "PENDING",
        ]
        assert all(step["receipt"] is None for step in report.json()["steps"])
        assert report.json()["effects"] == {
            "customers_created": 0,
            "crm_records_written": 0,
            "email_drafts_created": 0,
            "emails_sent": 0,
        }
        audit = client.get(f"/api/v1/runs/{run_id}/audit")
        assert audit.status_code == 200
        assert [event["event_type"] for event in audit.json()] == ["approval_recorded"]

        async def inspect() -> tuple[int, str, str]:
            async with database.session_factory() as db:
                approval_count = await db.scalar(
                    select(func.count()).select_from(Approval).where(Approval.run_id == run_id)
                )
                run = await db.scalar(select(Run).where(Run.id == run_id))
                return int(approval_count or 0), run.status, approved.json()["plan_hash"]

        approval_count, status, digest = run_db(inspect())
        assert approval_count == 1
        assert status == "WAITING_APPROVAL"
        assert digest == preview["plan_hash"]
    finally:
        cleanup_run(run_id, (owner_name, approver_name))


def test_rejection_is_durable_and_terminal_without_business_effects(client: TestClient) -> None:
    run_id, owner_name, approver_name = seed_pending_run()
    try:
        csrf = login(client, approver_name)
        preview = client.get(f"/api/v1/runs/{run_id}/plan").json()
        rejected = client.post(
            f"/api/v1/runs/{run_id}/reject",
            headers={"Origin": TEST_ORIGIN, "X-CSRF-Token": csrf},
            json={
                "plan_version": 1,
                "plan_hash": preview["plan_hash"],
                "reason": "Synthetic details need correction.",
            },
        )
        assert rejected.status_code == 200
        assert rejected.json()["decision"] == "REJECTED"

        async def inspect() -> tuple[int, str]:
            async with database.session_factory() as db:
                approval_count = await db.scalar(
                    select(func.count()).select_from(Approval).where(Approval.run_id == run_id)
                )
                run = await db.scalar(select(Run).where(Run.id == run_id))
                return int(approval_count or 0), run.status

        approval_count, run_status = run_db(inspect())
        assert approval_count == 1
        assert run_status == "REJECTED"
    finally:
        cleanup_run(run_id, (owner_name, approver_name))


def test_demo_session_cannot_approve_private_plan(client: TestClient) -> None:
    run_id, owner_name, approver_name = seed_pending_run()
    try:
        approver = TestClient(client.app)
        login(approver, approver_name)
        preview = approver.get(f"/api/v1/runs/{run_id}/plan").json()
        demo = TestClient(client.app)
        demo_auth = demo.post("/api/v1/auth/demo", headers={"Origin": TEST_ORIGIN}).json()
        private_preview = demo.get(f"/api/v1/runs/{run_id}/plan")
        assert private_preview.status_code == 404
        response = demo.post(
            f"/api/v1/runs/{run_id}/approve",
            headers={"Origin": TEST_ORIGIN, "X-CSRF-Token": demo_auth["csrf_token"]},
            json={"plan_version": 1, "plan_hash": preview["plan_hash"]},
        )
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "approver_required"
    finally:
        cleanup_run(run_id, (owner_name, approver_name))


def test_another_operator_session_cannot_read_private_plan(client: TestClient) -> None:
    run_id, owner_name, approver_name = seed_pending_run()
    outsider_name = f"approval-outsider-{uuid4().hex[:12]}"

    async def seed_outsider() -> None:
        async with database.session_factory() as db:
            db.add(
                User(
                    username=outsider_name,
                    role="operator",
                    password_hash=PASSWORD_HASH.hash(SYNTHETIC_PASSWORD),
                )
            )
            await db.commit()

    run_db(seed_outsider())
    try:
        login(client, outsider_name)
        response = client.get(f"/api/v1/runs/{run_id}/plan")
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "run_unavailable"
    finally:
        cleanup_run(run_id, (owner_name, approver_name, outsider_name))


def test_approval_mutation_requires_trusted_origin_and_session_csrf(client: TestClient) -> None:
    run_id, owner_name, approver_name = seed_pending_run()
    try:
        csrf = login(client, approver_name)
        preview = client.get(f"/api/v1/runs/{run_id}/plan").json()
        body = {"plan_version": 1, "plan_hash": preview["plan_hash"]}
        missing_csrf = client.post(
            f"/api/v1/runs/{run_id}/approve",
            headers={"Origin": TEST_ORIGIN},
            json=body,
        )
        assert missing_csrf.status_code == 403
        assert missing_csrf.json()["error"]["code"] == "csrf_failed"
        wrong_csrf = client.post(
            f"/api/v1/runs/{run_id}/approve",
            headers={"Origin": TEST_ORIGIN, "X-CSRF-Token": "0" * 64},
            json=body,
        )
        assert wrong_csrf.status_code == 403
        assert wrong_csrf.json()["error"]["code"] == "csrf_failed"
        wrong_origin = client.post(
            f"/api/v1/runs/{run_id}/approve",
            headers={"Origin": "https://attacker.example", "X-CSRF-Token": csrf},
            json=body,
        )
        assert wrong_origin.status_code == 403
        assert wrong_origin.json()["error"]["code"] == "origin_not_allowed"

        async def approval_count() -> int:
            async with database.session_factory() as db:
                count = await db.scalar(
                    select(func.count()).select_from(Approval).where(Approval.run_id == run_id)
                )
                return int(count or 0)

        assert run_db(approval_count()) == 0
    finally:
        cleanup_run(run_id, (owner_name, approver_name))
