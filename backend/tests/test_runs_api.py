"""Session-scoped run history and consent checks for the dashboard API."""

from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select

from app.agent.checkpoints import open_postgres_checkpointer
from app.api.routers import auth as auth_router
from app.api.routers import runs as runs_router
from app.db.models import Customer, Run, RunPlan, UserSession
from app.db.session import database
from tests.conftest import TEST_ORIGIN, run_db, test_database_url


@pytest.fixture(autouse=True)
def reset_demo_rate_limits() -> None:
    """Keep one test's synthetic loopback requests from affecting another test."""
    auth_router.DEMO_LIMITER._buckets.clear()
    runs_router.DEMO_RUN_LIMITER._buckets.clear()


def test_run_history_is_session_scoped_and_paginated(client: TestClient) -> None:
    first = client.post("/api/v1/auth/demo", headers={"Origin": TEST_ORIGIN}).json()
    second_client = TestClient(client.app)
    second = second_client.post("/api/v1/auth/demo", headers={"Origin": TEST_ORIGIN}).json()
    first_id = UUID(first["session_id"])
    second_id = UUID(second["session_id"])
    first_run_ids = [uuid4(), uuid4()]
    second_run_id = uuid4()

    async def seed_and_clean() -> None:
        async with database.session_factory() as db:
            db.add_all(
                [
                    Run(
                        id=first_run_ids[0],
                        session_id=first_id,
                        status="NEEDS_INPUT",
                        current_plan_version=1,
                        mode="replay",
                    ),
                    Run(
                        id=first_run_ids[1],
                        session_id=first_id,
                        status="WAITING_APPROVAL",
                        mode="replay",
                    ),
                    Run(
                        id=second_run_id,
                        session_id=second_id,
                        status="COMPLETED",
                        mode="replay",
                    ),
                ]
            )
            await db.commit()

    run_db(seed_and_clean())
    first_page = client.get("/api/v1/runs?limit=1&offset=0")
    second_page = client.get("/api/v1/runs?limit=1&offset=1")
    outsider_page = second_client.get("/api/v1/runs")

    assert first_page.status_code == 200
    assert second_page.status_code == 200
    first_ids = {item["run_id"] for item in first_page.json()["items"]}
    second_page_ids = {item["run_id"] for item in second_page.json()["items"]}
    assert len(first_ids) == len(second_page_ids) == 1
    assert first_ids.isdisjoint(second_page_ids)
    assert len(outsider_page.json()["items"]) == 1
    assert first_page.json()["limit"] == 1
    assert first_page.json()["offset"] == 0
    outsider_report = second_client.get(f"/api/v1/runs/{first_run_ids[0]}/report")
    outsider_audit = second_client.get(f"/api/v1/runs/{first_run_ids[0]}/audit")
    assert outsider_report.status_code == 404
    assert outsider_audit.status_code == 404
    pending = client.get(f"/api/v1/runs/{first_run_ids[0]}/report")
    assert pending.status_code == 200
    assert pending.json()["status"] == "NEEDS_INPUT"
    assert pending.json()["receipt_count"] == 0

    own_ids = first_ids | second_page_ids

    async def cleanup() -> None:
        async with database.session_factory() as db:
            await db.execute(delete(Run).where(Run.id.in_(own_ids)))
            await db.execute(delete(Run).where(Run.session_id == second_id))
            await db.execute(delete(UserSession).where(UserSession.id.in_([first_id, second_id])))
            await db.commit()

    run_db(cleanup())


def test_run_creation_requires_explicit_consent(client: TestClient) -> None:
    session = client.post("/api/v1/auth/demo", headers={"Origin": TEST_ORIGIN}).json()
    response = client.post(
        "/api/v1/runs",
        headers={"Origin": TEST_ORIGIN, "X-CSRF-Token": session["csrf_token"]},
        json={"fixture_id": "acme_onboarding", "consent_confirmed": False},
    )

    assert response.status_code == 422


def test_demo_creates_scoped_fixture_plan_without_business_writes(client: TestClient) -> None:
    session = client.post("/api/v1/auth/demo", headers={"Origin": TEST_ORIGIN}).json()
    session_id = UUID(session["session_id"])
    created_run_id: UUID | None = None

    async def setup_checkpoint() -> None:
        async with open_postgres_checkpointer(test_database_url) as saver:
            await saver.setup()

    run_db(setup_checkpoint())
    try:
        response = client.post(
            "/api/v1/runs",
            headers={"Origin": TEST_ORIGIN, "X-CSRF-Token": session["csrf_token"]},
            json={"fixture_id": "acme_onboarding", "consent_confirmed": True},
        )
        assert response.status_code == 201
        created = response.json()
        created_run_id = UUID(created["run_id"])
        assert created["mode"] == "replay"
        assert created["fixture_id"] == "acme_onboarding"
        assert created["status"] == "WAITING_APPROVAL"

        listed = client.get("/api/v1/runs")
        assert listed.status_code == 200
        assert [item["run_id"] for item in listed.json()["items"]] == [str(created_run_id)]
        preview = client.get(f"/api/v1/runs/{created_run_id}/plan")
        assert preview.status_code == 200
        assert preview.json()["normalized_request"]["consent_confirmed"] is True
        original_hash = preview.json()["plan_hash"]

        corrected = client.post(
            f"/api/v1/runs/{created_run_id}/replan",
            headers={"Origin": TEST_ORIGIN, "X-CSRF-Token": session["csrf_token"]},
            json={"fixture_id": "northstar_onboarding", "consent_confirmed": True},
        )
        assert corrected.status_code == 200
        assert corrected.json()["plan_version"] == 2
        updated_preview = client.get(f"/api/v1/runs/{created_run_id}/plan")
        assert updated_preview.status_code == 200
        assert updated_preview.json()["plan_hash"] != original_hash
        assert updated_preview.json()["normalized_request"]["company_name"] == "Northstar Labs"

        async def scoped_customer_count() -> int:
            async with database.session_factory() as db:
                owner = await db.get(UserSession, session_id)
                assert owner is not None
                return int(
                    await db.scalar(
                        select(func.count())
                        .select_from(Customer)
                        .where(Customer.scope_id == owner.scope_id)
                    )
                )

        assert run_db(scoped_customer_count()) == 0
    finally:

        async def cleanup() -> None:
            if created_run_id is not None:
                async with open_postgres_checkpointer(test_database_url) as saver:
                    await saver.adelete_thread(str(created_run_id))
                async with database.session_factory() as db:
                    await db.execute(
                        RunPlan.__table__.delete().where(RunPlan.run_id == created_run_id)
                    )
                    await db.execute(delete(Run).where(Run.id == created_run_id))
                    await db.execute(delete(UserSession).where(UserSession.id == session_id))
                    await db.commit()
            else:
                async with database.session_factory() as db:
                    await db.execute(delete(UserSession).where(UserSession.id == session_id))
                    await db.commit()

        run_db(cleanup())
