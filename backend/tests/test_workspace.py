"""Behavioral workspace tests on synthetic, isolated PostgreSQL records."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.agent.checkpoints import open_postgres_checkpointer
from app.api.routers import auth as auth_router
from app.core.config import get_settings
from app.core.security import create_session_token, hash_session_token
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
from app.db.workspace_models import (
    CustomerImport,
    CustomerImportRow,
    OnboardingTask,
    OnboardingTemplate,
)
from app.llm.base import ProviderResult
from app.schemas.planning import (
    CreateCustomerArguments,
    CreateCustomerStep,
    NormalizedRequest,
    ProposedPlan,
)
from app.schemas.workspace import WorkspaceContext
from app.services.workspace import parse_csv
from tests.conftest import TEST_ORIGIN, run_db, test_database_url
from tests.test_approvals import PASSWORD_HASH, SYNTHETIC_PASSWORD, login


@pytest.fixture
def workspace_users() -> Iterator[tuple[str, str, str, UUID]]:
    names = tuple(
        f"workspace-{role}-{uuid4().hex[:10]}" for role in ("owner", "reviewer", "outsider")
    )

    async def seed() -> UUID:
        async with database.session_factory() as db:
            users = [
                User(
                    username=name,
                    role="approver" if index == 1 else "operator",
                    password_hash=PASSWORD_HASH.hash(SYNTHETIC_PASSWORD),
                )
                for index, name in enumerate(names)
            ]
            db.add_all(users)
            await db.flush()
            scope = uuid4()
            db.add(
                UserSession(
                    token_hash=hash_session_token(create_session_token()),
                    user_id=users[0].id,
                    role="operator",
                    scope_id=scope,
                    mode="replay",
                    expires_at=datetime.now(UTC) + timedelta(hours=1),
                )
            )
            customer = Customer(
                scope_id=scope,
                company_name="Workspace Example",
                contact_name="Demo Contact",
                contact_email="contact@workspace.test",
            )
            db.add(customer)
            await db.commit()
            return customer.id

    async def cleanup() -> None:
        async with database.session_factory() as db:
            user_ids = list(await db.scalars(select(User.id).where(User.username.in_(names))))
            session_ids = list(
                await db.scalars(select(UserSession.id).where(UserSession.user_id.in_(user_ids)))
            )
            scopes = list(
                await db.scalars(
                    select(UserSession.scope_id).where(UserSession.id.in_(session_ids))
                )
            )
            run_ids = list(await db.scalars(select(Run.id).where(Run.session_id.in_(session_ids))))
            for run_id in run_ids:
                async with open_postgres_checkpointer(test_database_url) as saver:
                    await saver.adelete_thread(str(run_id))
            batches = select(CustomerImport.id).where(CustomerImport.owner_user_id.in_(user_ids))
            await db.execute(
                delete(CustomerImportRow).where(CustomerImportRow.import_id.in_(batches))
            )
            await db.execute(
                delete(CustomerImport).where(CustomerImport.owner_user_id.in_(user_ids))
            )
            await db.execute(
                delete(OnboardingTemplate).where(OnboardingTemplate.owner_user_id.in_(user_ids))
            )
            for model in (Approval, AuditEvent, ExecutionClaim, StepAttempt, ToolReceipt, RunPlan):
                await db.execute(delete(model).where(model.run_id.in_(run_ids)))
            await db.execute(delete(Run).where(Run.id.in_(run_ids)))
            for model in (OnboardingTask, EmailOutbox, CrmRecord, Customer):
                await db.execute(delete(model).where(model.scope_id.in_(scopes)))
            await db.execute(delete(UserSession).where(UserSession.id.in_(session_ids)))
            await db.execute(delete(User).where(User.id.in_(user_ids)))
            await db.commit()

    auth_router.LOGIN_LIMITER._buckets.clear()
    auth_router.DEMO_LIMITER._buckets.clear()
    customer_id = run_db(seed())
    try:
        yield names[0], names[1], names[2], customer_id
    finally:
        run_db(cleanup())


def headers(csrf: str) -> dict[str, str]:
    return {"Origin": TEST_ORIGIN, "X-CSRF-Token": csrf}


def test_concurrent_intake_reservations_reuse_one_owner_bound_request(
    client: TestClient, workspace_users: tuple[str, str, str, UUID]
) -> None:
    import asyncio

    from app.schemas.workspace_intake import WorkspaceIntake
    from app.services.intake_submissions import reserve_intake

    owner, _, outsider, _ = workspace_users
    login(client, owner)
    session_id = UUID(client.get("/api/v1/auth/me").json()["session_id"])
    payload = WorkspaceIntake(
        submission_id=uuid4(),
        synthetic_confirmed=True,
        consent_confirmed=True,
        company_name="Concurrent synthetic example",
        contact_name="Demo Contact",
        contact_email="concurrent@example.test",
    )

    async def reserve() -> tuple[UUID, bool]:
        async with database.session_factory() as db:
            actor = await db.get(UserSession, session_id)
            assert actor is not None
            run, created = await reserve_intake(db, actor, payload)
            return run.id, created

    async def exercise() -> None:
        results = await asyncio.gather(reserve(), reserve())
        assert results[0][0] == results[1][0]
        assert sorted(result[1] for result in results) == [False, True]

    run_db(exercise())
    assert (
        client.get(f"/api/v1/workspace/intake-submissions/{payload.submission_id}").status_code
        == 200
    )
    login(client, outsider)
    assert (
        client.get(f"/api/v1/workspace/intake-submissions/{payload.submission_id}").status_code
        == 404
    )


def test_customer_access_survives_relogin_and_is_isolated(
    client: TestClient, workspace_users: tuple[str, str, str, UUID]
) -> None:
    owner, reviewer, outsider, customer_id = workspace_users
    csrf = login(client, owner)
    first = client.get("/api/v1/auth/me").json()
    assert client.get(f"/api/v1/workspace/customers/{customer_id}").status_code == 200
    client.post("/api/v1/auth/logout", headers=headers(csrf))
    login(client, owner)
    second = client.get("/api/v1/auth/me").json()
    assert second["session_id"] != first["session_id"]
    page = client.get("/api/v1/workspace/customers?q=Workspace&limit=1&offset=0").json()
    assert page["total"] == 1 and page["items"][0]["id"] == str(customer_id)
    login(client, outsider)
    assert client.get(f"/api/v1/workspace/customers/{customer_id}").status_code == 404
    assert client.get("/api/v1/workspace/customers").json()["total"] == 0
    login(client, reviewer)
    assert client.get(f"/api/v1/workspace/customers/{customer_id}").status_code == 200
    client.post("/api/v1/auth/demo", headers={"Origin": TEST_ORIGIN})
    assert client.get(f"/api/v1/workspace/customers/{customer_id}").status_code == 404


def test_profile_change_needs_independent_approval_and_real_mcp_receipt(
    client: TestClient, workspace_users: tuple[str, str, str, UUID]
) -> None:
    owner, reviewer, _, customer_id = workspace_users
    csrf = login(client, owner)
    profile = {
        "industry": "Manufacturing",
        "requirements": "Fictional bricks",
        "preferred_language": "Tamil",
        "notes": "Synthetic notes",
    }
    body = {"customer_id": str(customer_id), "expected_revision": 1, "profile": profile}
    path = f"/api/v1/workspace/customers/{customer_id}"
    assert (
        client.post(
            path + "/profile-changes", json=body, headers={"Origin": TEST_ORIGIN}
        ).status_code
        == 403
    )
    created = client.post(path + "/profile-changes", json=body, headers=headers(csrf))
    assert created.status_code == 200, created.text
    run_id = created.json()["run_id"]
    assert created.json()["status"] == "WAITING_APPROVAL"
    assert client.get(path).json()["profile"]["industry"] == ""
    preview = client.get(f"/api/v1/runs/{run_id}/plan").json()
    binding = {"plan_version": 1, "plan_hash": preview["plan_hash"]}
    assert (
        client.post(
            f"/api/v1/runs/{run_id}/approve", json=binding, headers=headers(csrf)
        ).status_code
        == 403
    )
    client.post("/api/v1/auth/logout", headers=headers(csrf))
    reviewer_csrf = login(client, reviewer)
    assert (
        client.post(
            f"/api/v1/runs/{run_id}/approve", json=binding, headers=headers(reviewer_csrf)
        ).status_code
        == 200
    )
    resumed = client.post(
        f"/api/v1/runs/{run_id}/resume", json=binding, headers=headers(reviewer_csrf)
    )
    assert resumed.status_code == 200, resumed.text
    assert resumed.json()["status"] == "COMPLETED"
    saved = client.get(path).json()
    assert saved["revision"] == 2 and saved["profile"] == profile
    report = client.get(f"/api/v1/runs/{run_id}/report").json()
    assert report["verification_passed"] is True and report["receipt_count"] == 1
    assert report["effects"]["customers_created"] == 0
    assert (
        client.post(
            f"/api/v1/runs/{run_id}/resume", json=binding, headers=headers(reviewer_csrf)
        ).status_code
        == 409
    )
    login(client, owner)
    csrf = client.get("/api/v1/auth/me").json()["csrf_token"]
    assert (
        client.post(path + "/profile-changes", json=body, headers=headers(csrf)).status_code == 409
    )


@pytest.mark.parametrize("change_kind", ["task", "profile"])
def test_customer_changes_are_proposals_and_rejection_has_no_effect(
    client: TestClient,
    workspace_users: tuple[str, str, str, UUID],
    monkeypatch: pytest.MonkeyPatch,
    change_kind: str,
) -> None:
    owner, reviewer, _, customer_id = workspace_users
    csrf = login(client, owner)
    body = {
        "customer_id": str(customer_id),
        "task_id": None,
        "expected_revision": 0,
        "task": {"title": "Review synthetic needs", "due_date": "2000-01-01"},
    }
    path = f"/api/v1/workspace/customers/{customer_id}"
    if change_kind == "profile":
        body = {
            "customer_id": str(customer_id),
            "expected_revision": 1,
            "profile": {"industry": "Synthetic industry"},
        }
    result = client.post(path + f"/{change_kind}-changes", json=body, headers=headers(csrf))
    assert result.status_code == 200, result.text
    run_id = result.json()["run_id"]
    assert client.get(path + "/tasks").json() == []
    reviewer_csrf = login(client, reviewer)
    plan = client.get(f"/api/v1/runs/{run_id}/plan").json()
    binding = {"plan_version": 1, "plan_hash": plan["plan_hash"]}
    assert (
        client.post(
            f"/api/v1/runs/{run_id}/reject", json=binding, headers=headers(reviewer_csrf)
        ).status_code
        == 422
    )
    binding["reason"] = "Task needs clarification."
    assert (
        client.post(
            f"/api/v1/runs/{run_id}/reject", json=binding, headers=headers(reviewer_csrf)
        ).status_code
        == 200
    )
    assert client.get(path + "/tasks").json() == []
    comparison = client.get(f"/api/v1/workspace/requests/{run_id}/comparison?version=1").json()
    assert comparison["reason"] == "Task needs clarification."

    # Rejected changes must never be converted into new-customer onboarding.
    from pydantic import SecretStr

    settings = get_settings()
    monkeypatch.setattr(settings, "llm_mode", "live")
    monkeypatch.setattr(settings, "llm_live_enabled", True)
    monkeypatch.setattr(settings, "groq_api_key", SecretStr("synthetic-not-a-key"))

    async def unexpected_planning(*args: object, **kwargs: object) -> None:
        raise AssertionError("Invalid follow-ups must be rejected before planning")

    monkeypatch.setattr(
        "app.services.workspace_operations.plan_private_intake", unexpected_planning
    )
    operator_csrf = login(client, owner)
    before = client.get("/api/v1/workspace/requests").json()["total"]
    follow_up = client.post(
        "/api/v1/workspace/intake",
        json={
            "company_name": "Synthetic follow-up",
            "contact_name": "Demo Contact",
            "contact_email": "followup@workspace.test",
            "synthetic_confirmed": True,
            "consent_confirmed": True,
            "follow_up_run_id": run_id,
        },
        headers=headers(operator_csrf),
    )
    assert follow_up.status_code == 409, follow_up.text
    assert follow_up.json()["error"]["code"] == "follow_up_unavailable"
    assert client.get("/api/v1/workspace/requests").json()["total"] == before
    assert client.get(path).json()["profile"]["industry"] == ""
    assert client.get(path + "/tasks").json() == []


def test_templates_are_versioned_and_invalid_dependencies_are_denied(
    client: TestClient, workspace_users: tuple[str, str, str, UUID]
) -> None:
    owner, _, outsider, _ = workspace_users
    csrf = login(client, owner)
    definition = {
        "name": "Synthetic template",
        "actions": ["create_customer"],
        "instructions": "Use concise wording",
    }
    created = client.post("/api/v1/workspace/templates", json=definition, headers=headers(csrf))
    assert created.status_code == 200, created.text
    template = created.json()
    definition.update(expected_version=1, instructions="Second version instructions")
    version = client.post(
        f"/api/v1/workspace/templates/{template['id']}/versions",
        json=definition,
        headers=headers(csrf),
    )
    assert version.status_code == 200 and version.json()["version"] == 2
    assert (
        client.post(
            f"/api/v1/workspace/templates/{template['id']}/versions",
            json=definition,
            headers=headers(csrf),
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/v1/workspace/templates",
            json={"name": "Invalid", "actions": ["upsert_crm"]},
            headers=headers(csrf),
        ).status_code
        == 422
    )
    login(client, outsider)
    assert all(t["id"] != template["id"] for t in client.get("/api/v1/workspace/templates").json())


def test_csv_validation_duplicates_correction_and_import_isolation(
    client: TestClient, workspace_users: tuple[str, str, str, UUID]
) -> None:
    owner, _, outsider, _ = workspace_users
    csrf = login(client, owner)
    csv_text = "company_name,contact_name,contact_email\nOne Labs,Demo Name,CONTACT@workspace.test\nTwo Labs,Demo Name,new@example.test\nThree Labs,Demo Name,new@example.test\n"
    created = client.post(
        "/api/v1/workspace/imports",
        json={"filename": "synthetic.csv", "content": csv_text, "synthetic_confirmed": True},
        headers=headers(csrf),
    )
    assert created.status_code == 200, created.text
    batch = created.json()
    assert len(batch["rows"]) == 3 and all(row["errors"] for row in batch["rows"])
    row = batch["rows"][2]
    changed = client.post(
        f"/api/v1/workspace/imports/{batch['id']}/rows/{row['id']}",
        json={
            "company_name": "Three Labs",
            "contact_name": "Demo Name",
            "contact_email": "third@example.test",
            "expected_revision": row["revision"],
        },
        headers=headers(csrf),
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["rows"][1]["errors"] == []
    assert changed.json()["rows"][2]["errors"] == []
    login(client, outsider)
    assert client.get(f"/api/v1/workspace/imports/{batch['id']}").status_code == 404


@pytest.mark.parametrize(
    "content",
    [
        "company_name,contact_email\nA,a@example.test",
        "company_name,contact_name,contact_email,extra\nA,B,c@example.test,no",
        "company_name,contact_name,contact_email\n" + "Aaa,Bbb,c@example.test\n" * 51,
        "company_name,contact_name,contact_email\nA,B,c@example.test,extra",
    ],
)
def test_csv_rejects_unsafe_shapes_and_excess_rows(content: str) -> None:
    from app.core.errors import ApiError

    with pytest.raises(ApiError) as error:
        parse_csv(content)
    assert getattr(error.value, "status_code", None) == 422


def test_workspace_intake_and_import_plan_once_use_fake_inference(
    client: TestClient, workspace_users: tuple[str, str, str, UUID], monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.services import runs as run_services

    owner, reviewer, _, _ = workspace_users
    settings = get_settings()
    monkeypatch.setattr(settings, "llm_mode", "live")
    monkeypatch.setattr(settings, "llm_live_enabled", True)
    from pydantic import SecretStr

    monkeypatch.setattr(settings, "groq_api_key", SecretStr("synthetic-not-a-key"))
    seen: list[WorkspaceContext | None] = []

    async def fake_plan(
        request: NormalizedRequest, *, session_id: UUID, db: object
    ) -> ProviderResult:
        seen.append(request.workspace)
        return ProviderResult(
            plan=ProposedPlan(
                steps=[
                    CreateCustomerStep(
                        tool="create_customer",
                        arguments=CreateCustomerArguments(
                            company_name=request.company_name,
                            contact_name=request.contact_name,
                            contact_email=request.contact_email,
                        ),
                    )
                ]
            ),
            mode="live",
            model="fake-inference",
            prompt_version="test",
            latency_ms=0,
            input_tokens=0,
            output_tokens=0,
        )

    monkeypatch.setattr(run_services, "plan_live", fake_plan)
    csrf = login(client, owner)
    template_definition = {
        "name": "Initial snapshot template",
        "actions": ["create_customer"],
        "tasks": [{"title": "Original approved task"}],
    }
    template = client.post(
        "/api/v1/workspace/templates", json=template_definition, headers=headers(csrf)
    ).json()
    payload = {
        "company_name": "New Example",
        "submission_id": str(uuid4()),
        "contact_name": "Demo Name",
        "contact_email": "new@intake.test",
        "template_id": template["id"],
        "profile": {"industry": "Synthetic services"},
        "synthetic_confirmed": True,
        "consent_confirmed": True,
    }
    result = client.post("/api/v1/workspace/intake", json=payload, headers=headers(csrf))
    assert result.status_code == 200, result.text
    assert result.json()["status"] == "WAITING_APPROVAL"
    assert seen[0] and seen[0].profile.industry == "Synthetic services"
    first_run = result.json()["run_id"]
    repeated_intake = client.post("/api/v1/workspace/intake", json=payload, headers=headers(csrf))
    assert repeated_intake.status_code == 200 and repeated_intake.json()["run_id"] == first_run
    assert len(seen) == 1
    recovered_submission = client.get(
        f"/api/v1/workspace/intake-submissions/{payload['submission_id']}"
    )
    assert (
        recovered_submission.status_code == 200
        and recovered_submission.json()["run_id"] == first_run
    )
    assert (
        client.post(
            "/api/v1/workspace/intake",
            json={**payload, "company_name": "Conflicting content"},
            headers=headers(csrf),
        ).status_code
        == 409
    )
    assert len(seen) == 1
    preview = client.get(f"/api/v1/runs/{first_run}/plan").json()
    template_definition.update(expected_version=1, tasks=[{"title": "New template task"}])
    assert (
        client.post(
            f"/api/v1/workspace/templates/{template['id']}/versions",
            json=template_definition,
            headers=headers(csrf),
        ).status_code
        == 200
    )
    assert client.get(f"/api/v1/runs/{first_run}/plan").json()["plan_hash"] == preview["plan_hash"]
    reviewer_client = TestClient(client.app)
    reviewer_csrf = login(reviewer_client, reviewer)
    binding = {"plan_version": 1, "plan_hash": preview["plan_hash"]}
    assert (
        reviewer_client.post(
            f"/api/v1/runs/{first_run}/approve", json=binding, headers=headers(reviewer_csrf)
        ).status_code
        == 200
    )
    executed = reviewer_client.post(
        f"/api/v1/runs/{first_run}/resume", json=binding, headers=headers(reviewer_csrf)
    )
    assert executed.status_code == 200, executed.text
    assert executed.json()["status"] == "COMPLETED"
    report = client.get(f"/api/v1/runs/{first_run}/report").json()
    customer_id = report["steps"][0]["receipt"]["record_id"]
    assert report["verification_passed"] is True and report["effects"]["customers_created"] == 1
    assert (
        client.get(f"/api/v1/workspace/customers/{customer_id}").json()["profile"]["industry"]
        == "Synthetic services"
    )
    assert [
        t["title"] for t in client.get(f"/api/v1/workspace/customers/{customer_id}/tasks").json()
    ] == ["Original approved task"]
    assert client.get(f"/api/v1/workspace/requests?customer_id={customer_id}").json()["total"] == 1
    csv_text = "company_name,contact_name,contact_email,template_id\nImport Example,Demo Name,import@example.test,customer-only"
    batch = client.post(
        "/api/v1/workspace/imports",
        json={"filename": "example.csv", "content": csv_text, "synthetic_confirmed": True},
        headers=headers(csrf),
    ).json()
    endpoint = f"/api/v1/workspace/imports/{batch['id']}/rows/{batch['rows'][0]['id']}/plan"
    row_plan = client.post(
        endpoint,
        json={"synthetic_confirmed": True, "consent_confirmed": True},
        headers=headers(csrf),
    )
    assert row_plan.status_code == 200, row_plan.text
    repeated = client.post(
        endpoint,
        json={"synthetic_confirmed": True, "consent_confirmed": True},
        headers=headers(csrf),
    )
    assert repeated.json()["run_id"] == row_plan.json()["run_id"]
    assert len(seen) == 2
    imported_run = row_plan.json()["run_id"]
    preview = reviewer_client.get(f"/api/v1/runs/{imported_run}/plan").json()
    rejected = reviewer_client.post(
        f"/api/v1/runs/{imported_run}/reject",
        json={
            "plan_version": 1,
            "plan_hash": preview["plan_hash"],
            "reason": "Use corrected fictional details.",
        },
        headers=headers(reviewer_csrf),
    )
    assert rejected.status_code == 200
    follow_up = client.post(
        "/api/v1/workspace/intake",
        json={
            **payload,
            "submission_id": str(uuid4()),
            "contact_email": "followup@example.test",
            "follow_up_run_id": imported_run,
        },
        headers=headers(csrf),
    )
    assert follow_up.status_code == 200, follow_up.text
    follow_up_id = follow_up.json()["run_id"]
    assert (
        client.get(f"/api/v1/runs/{follow_up_id}/plan").json()["normalized_request"]["workspace"][
            "follow_up_run_id"
        ]
        == imported_run
    )
    assert client.get(f"/api/v1/runs/{imported_run}/report").json()["status"] == "REJECTED"
    duplicate = client.post(
        "/api/v1/workspace/intake",
        json={**payload, "submission_id": str(uuid4()), "contact_email": "contact@workspace.test"},
        headers=headers(csrf),
    )
    assert duplicate.status_code == 200 and duplicate.json()["status"] == "NEEDS_INPUT"
    assert len(seen) == 3
    monkeypatch.setattr(settings, "llm_mode", "replay")
    csrf = login(client, owner)
    cross_mode = client.post(
        f"/api/v1/runs/{follow_up_id}/replan",
        json={"fixture_id": "acme_onboarding", "consent_confirmed": True},
        headers=headers(csrf),
    )
    assert cross_mode.status_code == 409


def test_manual_task_revisions_are_verified_and_do_not_complete_onboarding(
    client: TestClient, workspace_users: tuple[str, str, str, UUID]
) -> None:
    owner, reviewer, _, customer_id = workspace_users
    csrf = login(client, owner)
    reviewer_client = TestClient(client.app)
    reviewer_csrf = login(reviewer_client, reviewer)
    path = f"/api/v1/workspace/customers/{customer_id}"

    def approve_and_execute(run_id: str) -> None:
        preview = reviewer_client.get(f"/api/v1/runs/{run_id}/plan").json()
        binding = {"plan_version": 1, "plan_hash": preview["plan_hash"]}
        assert (
            reviewer_client.post(
                f"/api/v1/runs/{run_id}/approve", json=binding, headers=headers(reviewer_csrf)
            ).status_code
            == 200
        )
        result = reviewer_client.post(
            f"/api/v1/runs/{run_id}/resume", json=binding, headers=headers(reviewer_csrf)
        )
        assert result.status_code == 200, result.text
        assert result.json()["status"] == "COMPLETED"

    body = {
        "customer_id": str(customer_id),
        "expected_revision": 0,
        "task": {"title": "Review synthetic requirements", "due_date": "2000-01-01"},
    }
    proposed = client.post(path + "/task-changes", json=body, headers=headers(csrf))
    assert proposed.status_code == 200, proposed.text
    first_run = proposed.json()["run_id"]
    approve_and_execute(first_run)
    tasks = client.get(path + "/tasks").json()
    assert len(tasks) == 1 and tasks[0]["overdue"] is True
    task = tasks[0]
    body = {
        "customer_id": str(customer_id),
        "task_id": task["id"],
        "expected_revision": 1,
        "task": {
            "title": task["title"],
            "due_date": task["due_date"],
            "status": "DONE",
            "completion_note": "Reviewed fictional data.",
        },
    }
    proposed = client.post(path + "/task-changes", json=body, headers=headers(csrf))
    assert proposed.status_code == 200, proposed.text
    assert client.get(path + "/tasks").json()[0]["status"] == "TODO"
    second_run = proposed.json()["run_id"]
    approve_and_execute(second_run)
    saved = client.get(path + "/tasks").json()[0]
    assert saved["revision"] == 2 and saved["status"] == "DONE" and saved["overdue"] is False
    assert client.get(path).json()["workflow_status"] == "LEGACY"
    assert client.get(f"/api/v1/runs/{first_run}/report").json()["verification_passed"] is True
    assert client.get(f"/api/v1/runs/{second_run}/report").json()["verification_passed"] is True
    counts = client.get("/api/v1/workspace/overview").json()["counts"]
    assert counts["customers"] == 1 and counts["open_tasks"] == 0
    assert counts["COMPLETED"] == 0

    async def corrupt_task() -> None:
        async with database.session_factory() as db:
            row = await db.get(OnboardingTask, UUID(task["id"]))
            assert row is not None
            row.status = "IN_PROGRESS"
            await db.commit()

    run_db(corrupt_task())
    assert client.get(f"/api/v1/runs/{first_run}/report").json()["verification_passed"] is False
    assert client.get(f"/api/v1/runs/{second_run}/report").json()["verification_passed"] is False


def test_disabled_requester_blocks_new_approval(
    client: TestClient, workspace_users: tuple[str, str, str, UUID]
) -> None:
    owner, reviewer, _, customer_id = workspace_users
    csrf = login(client, owner)
    proposal = client.post(
        f"/api/v1/workspace/customers/{customer_id}/profile-changes",
        json={
            "customer_id": str(customer_id),
            "expected_revision": 1,
            "profile": {"industry": "Synthetic"},
        },
        headers=headers(csrf),
    ).json()

    async def disable() -> None:
        async with database.session_factory() as db:
            user = await db.scalar(select(User).where(User.username == owner))
            assert user is not None
            user.is_active = False
            await db.commit()

    run_db(disable())
    csrf = login(client, reviewer)
    preview = client.get(f"/api/v1/runs/{proposal['run_id']}/plan").json()
    assert preview["owner_session_active"] is False
    result = client.post(
        f"/api/v1/runs/{proposal['run_id']}/approve",
        json={"plan_version": 1, "plan_hash": preview["plan_hash"]},
        headers=headers(csrf),
    )
    assert result.status_code == 409


def test_workspace_model_context_excludes_notes_and_tasks() -> None:
    from app.llm.groq import planner_intake, workspace_token_reservation
    from app.schemas.workspace import CustomerProfile, TaskValues

    request = NormalizedRequest(
        company_name="Synthetic Example",
        contact_name="Demo Contact",
        contact_email="demo@example.test",
        consent_confirmed=True,
        requested_actions=["create_customer"],
        workspace=WorkspaceContext(
            profile=CustomerProfile(notes="Do not transmit these stored notes"),
            tasks=[TaskValues(title="Do not transmit checklist state")],
            template_instructions="Use a concise fictional draft.",
        ),
    )
    import json

    payload = json.dumps(planner_intake(request))
    assert "Do not transmit" not in payload
    assert "concise fictional draft" in payload
    assert workspace_token_reservation(request) > 2048


def test_concurrent_legacy_scopes_cannot_create_duplicate_customers() -> None:
    import asyncio

    from app.mcp_tools.execution import ToolExecutionDenied, execute_approved_step
    from tests.test_mcp_tools import (
        COMPANY_NAME,
        CONTACT_EMAIL,
        CONTACT_NAME,
        _remove_execution_fixture,
        _seed_execution_fixture,
    )

    first = run_db(_seed_execution_fixture(approved=True))
    second = run_db(_seed_execution_fixture(approved=True))

    async def exercise() -> list[str]:
        async with database.session_factory() as db:
            owner = await db.get(UserSession, second.requester_session_id)
            assert owner is not None
            owner.user_id = first.requester_user_id
            await db.commit()

        async def create(invocation) -> str:
            try:
                async with database.session_factory() as db, db.begin():
                    await execute_approved_step(
                        db,
                        invocation=invocation,
                        tool="create_customer",
                        arguments=CreateCustomerArguments(
                            company_name=COMPANY_NAME,
                            contact_name=CONTACT_NAME,
                            contact_email=CONTACT_EMAIL,
                        ),
                    )
                return "created"
            except ToolExecutionDenied as error:
                return error.code

        outcomes = await asyncio.gather(create(first.invocation), create(second.invocation))
        async with database.session_factory() as db:
            rows = list(
                await db.scalars(
                    select(Customer).where(Customer.scope_id.in_((first.scope_id, second.scope_id)))
                )
            )
            assert len(rows) == 1
        return sorted(outcomes)

    try:
        assert run_db(exercise()) == ["created", "duplicate_customer"]
    finally:
        run_db(_remove_execution_fixture(second))
        run_db(_remove_execution_fixture(first))
