"""Custom private intake uses the real persisted graph, with fake inference only."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import delete, func, select

from app.agent.checkpoints import open_postgres_checkpointer
from app.core.config import Settings
from app.core.security import (
    SESSION_COOKIE_NAME,
    create_session_token,
    csrf_token_for_session,
    hash_session_token,
)
from app.db.models import CrmRecord, Customer, EmailOutbox, Run, RunPlan, User, UserSession
from app.db.session import database
from app.llm.base import ProviderResult
from app.schemas.planning import NormalizedRequest, ProposedPlan
from tests.conftest import TEST_ORIGIN, run_db, test_database_url


def test_private_custom_intake_replans_and_never_writes_before_approval(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id, session_id, scope_id = uuid4(), uuid4(), uuid4()
    token = create_session_token()
    created: list[UUID] = []
    calls: list[NormalizedRequest] = []
    demo_sessions: list[UUID] = []
    settings = Settings(
        _env_file=None,
        database_url=test_database_url,
        llm_mode="live",
        llm_live_enabled=True,
        groq_api_key=SecretStr("synthetic-key"),
    )
    monkeypatch.setattr("app.api.routers.runs.get_settings", lambda: settings)
    monkeypatch.setattr("app.api.routers.auth.get_settings", lambda: settings)

    async def fake_plan(request: NormalizedRequest, **kwargs: object) -> ProviderResult:
        calls.append(request)
        plan = ProposedPlan.model_validate(
            {
                "steps": [
                    {
                        "tool": "create_customer",
                        "arguments": {
                            "company_name": request.company_name,
                            "contact_name": request.contact_name,
                            "contact_email": request.contact_email,
                        },
                    },
                    {"tool": "upsert_crm", "arguments": {"contact_email": request.contact_email}},
                    {
                        "tool": "draft_welcome_email",
                        "arguments": {
                            "contact_email": request.contact_email,
                            "subject": "Welcome",
                            "body": "Hello synthetic customer",
                        },
                    },
                ]
            }
        )
        return ProviderResult(
            mode="live",
            plan=plan,
            model="fake-test",
            prompt_version="test",
            latency_ms=0,
            input_tokens=None,
            output_tokens=None,
        )

    monkeypatch.setattr("app.services.runs.plan_live", fake_plan)

    async def seed() -> None:
        async with database.session_factory() as db:
            db.add(
                User(
                    id=user_id,
                    username=f"intake-{user_id.hex}",
                    role="operator",
                    password_hash="synthetic-test-hash",
                )
            )
            db.add(
                UserSession(
                    id=session_id,
                    user_id=user_id,
                    scope_id=scope_id,
                    role="operator",
                    mode="live",
                    token_hash=hash_session_token(token),
                    expires_at=datetime.now(UTC) + timedelta(hours=1),
                )
            )
            await db.commit()

    run_db(seed())
    client.cookies.set(SESSION_COOKIE_NAME, token)
    headers = {"Origin": TEST_ORIGIN, "X-CSRF-Token": csrf_token_for_session(token)}
    payload = {
        "company_name": "Orchid Test Works",
        "contact_name": "Asha Test",
        "contact_email": "asha@orchid.test",
        "consent_confirmed": True,
        "synthetic_confirmed": True,
        "workspace": {
            "profile": {"industry": "Synthetic research"},
            "template_id": "standard",
            "template_version": 7,
            "template_instructions": "Preserve this synthetic template snapshot.",
            "tasks": [{"title": "Review documents", "description": "Synthetic files only"}],
        },
    }
    try:
        assert client.get("/api/v1/auth/me").json()["can_create_runs"] is True
        assert (
            client.post(
                "/api/v1/runs/live", json=payload, headers={"Origin": TEST_ORIGIN}
            ).status_code
            == 403
        )
        response = client.post("/api/v1/runs/live", json=payload, headers=headers)
        assert response.status_code == 201, response.text
        result = response.json()
        run_id = UUID(result["run_id"])
        created.append(run_id)
        assert result["status"] == "WAITING_APPROVAL" and len(calls) == 1
        preview = client.get(f"/api/v1/runs/{run_id}/plan").json()
        assert preview["normalized_request"]["company_name"] == "Orchid Test Works"
        first_hash = preview["plan_hash"]
        corrected = client.post(
            f"/api/v1/runs/{run_id}/live-replan",
            json={**payload, "company_name": "Orchid Second Test"},
            headers=headers,
        )
        assert corrected.status_code == 200 and corrected.json()["plan_version"] == 2
        assert client.get(f"/api/v1/runs/{run_id}/plan").json()["plan_hash"] != first_hash
        missing = client.post(
            f"/api/v1/runs/{run_id}/live-replan",
            json={**payload, "contact_email": None},
            headers=headers,
        )
        assert (
            missing.json()["status"] == "NEEDS_INPUT"
            and "contact_email" in missing.json()["missing_fields"]
        )
        assert len(calls) == 2
        saved_response = client.get(f"/api/v1/workspace/requests/{run_id}/clarification")
        assert saved_response.status_code == 200, saved_response.text
        saved = saved_response.json()
        assert saved["can_correct"] and saved["missing_fields"] == ["contact_email"]
        assert saved["intake"]["workspace"]["template_version"] == 7
        correction = {
            "expected_version": saved["plan_version"],
            "company_name": "Orchid Corrected Test",
            "contact_name": "Asha Test",
            "contact_email": "asha@orchid.test",
            "request_text": "Corrected synthetic request",
            "consent_confirmed": True,
            "synthetic_confirmed": True,
        }
        assert (
            client.post(
                f"/api/v1/workspace/requests/{run_id}/correction",
                json={**correction, "synthetic_confirmed": False},
                headers=headers,
            ).status_code
            == 422
        )
        restored = client.post(
            f"/api/v1/workspace/requests/{run_id}/correction", json=correction, headers=headers
        )
        assert restored.status_code == 200, restored.text
        assert restored.json()["status"] == "WAITING_APPROVAL"
        assert calls[-1].workspace == calls[0].workspace and len(calls) == 3
        assert (
            client.post(
                f"/api/v1/workspace/requests/{run_id}/correction", json=correction, headers=headers
            ).status_code
            == 409
        )
        assert len(calls) == 3
        demo = client.post("/api/v1/auth/demo", headers={"Origin": TEST_ORIGIN})
        demo_sessions.append(UUID(demo.json()["session_id"]))
        assert client.get(f"/api/v1/workspace/requests/{run_id}/clarification").status_code == 404
        client.cookies.clear()
        client.cookies.set(SESSION_COOKIE_NAME, token)
        denied = client.post(
            f"/api/v1/runs/{run_id}/live-replan",
            json={**payload, "synthetic_confirmed": False},
            headers=headers,
        )
        assert denied.status_code == 422
        unsafe = client.post(
            f"/api/v1/runs/{run_id}/live-replan",
            json={**payload, "contact_email": "person@example.com"},
            headers=headers,
        )
        assert unsafe.json()["status"] == "FAILED" and len(calls) == 3

        async def inspect() -> None:
            async with database.session_factory() as db:
                for model in (Customer, CrmRecord, EmailOutbox):
                    assert (
                        await db.scalar(
                            select(func.count())
                            .select_from(model)
                            .where(model.scope_id == scope_id)
                        )
                        == 0
                    )
                owner = await db.get(UserSession, session_id)
                assert owner is not None
                owner.mode = "replay"
                await db.commit()

        run_db(inspect())
        assert client.post("/api/v1/runs/live", json=payload, headers=headers).status_code == 403
    finally:

        async def clean() -> None:
            for run_id in created:
                async with open_postgres_checkpointer(test_database_url) as saver:
                    await saver.adelete_thread(str(run_id))
            async with database.session_factory() as db:
                await db.execute(delete(RunPlan).where(RunPlan.run_id.in_(created)))
                await db.execute(delete(Run).where(Run.id.in_(created)))
                await db.execute(delete(UserSession).where(UserSession.id == session_id))
                await db.execute(delete(UserSession).where(UserSession.id.in_(demo_sessions)))
                await db.execute(delete(User).where(User.id == user_id))
                await db.commit()

        run_db(clean())
