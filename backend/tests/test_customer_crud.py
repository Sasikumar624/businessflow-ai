"""Approved CRUD effects and historical evidence on isolated synthetic records."""

from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.models import Customer, ToolReceipt
from app.db.session import database
from app.db.workspace_models import OnboardingTask
from tests import test_workspace
from tests.conftest import run_db
from tests.test_approvals import login
from tests.test_workspace import headers

workspace_users = test_workspace.workspace_users


def execute(client: TestClient, reviewer: str, run_id: str) -> None:
    csrf = login(client, reviewer)
    preview = client.get(f"/api/v1/runs/{run_id}/plan")
    assert preview.status_code == 200, preview.text
    binding = {
        "plan_version": preview.json()["plan_version"],
        "plan_hash": preview.json()["plan_hash"],
    }
    approved = client.post(f"/api/v1/runs/{run_id}/approve", json=binding, headers=headers(csrf))
    assert approved.status_code == 200, approved.text
    resumed = client.post(f"/api/v1/runs/{run_id}/resume", json=binding, headers=headers(csrf))
    assert resumed.status_code == 200, resumed.text
    assert resumed.json()["status"] == "COMPLETED", resumed.text


def test_customer_crud_requires_approval_and_preserves_historical_receipts(
    client: TestClient, workspace_users: tuple[str, str, str, UUID]
) -> None:
    owner, reviewer, outsider, _ = workspace_users
    csrf = login(client, owner)
    payload = {
        "submission_id": str(uuid4()),
        "company_name": "Manual Synthetic",
        "contact_name": "Demo Person",
        "contact_email": "manual@crud.test",
        "synthetic_confirmed": True,
        "consent_confirmed": True,
    }
    created = client.post("/api/v1/workspace/customers", json=payload, headers=headers(csrf))
    assert created.status_code == 201, created.text
    run_id = created.json()["run_id"]
    assert created.json()["status"] == "WAITING_APPROVAL"
    assert client.get("/api/v1/workspace/customers?q=manual@crud.test").json()["total"] == 0
    repeated = client.post("/api/v1/workspace/customers", json=payload, headers=headers(csrf))
    assert repeated.status_code == 201 and repeated.json()["run_id"] == run_id
    preview = client.get(f"/api/v1/runs/{run_id}/plan").json()
    assert preview["model"] == "human-authored" and len(preview["plan"]["steps"]) == 1
    execute(client, reviewer, run_id)
    csrf = login(client, owner)
    customer = client.get("/api/v1/workspace/customers?q=manual@crud.test").json()["items"][0]
    path = f"/api/v1/workspace/customers/{customer['id']}"
    update = {
        "customer_id": customer["id"],
        "expected_revision": 1,
        "profile": customer["profile"],
        "details": {
            "company_name": "Updated Synthetic",
            "contact_name": "Changed Person",
            "contact_email": "updated@crud.test",
        },
    }
    proposed = client.patch(path, json=update, headers=headers(csrf))
    assert proposed.status_code == 200, proposed.text
    update_run = proposed.json()["run_id"]
    assert client.get(path).json()["company_name"] == "Manual Synthetic"
    execute(client, reviewer, update_run)
    csrf = login(client, owner)
    saved = client.get(path).json()
    assert saved["company_name"] == "Updated Synthetic" and saved["revision"] == 2
    assert saved["contact_email"] == "updated@crud.test"
    assert client.get(f"/api/v1/runs/{run_id}/report").json()["verification_passed"]
    assert client.patch(path, json=update, headers=headers(csrf)).status_code == 409
    assert (
        client.request(
            "DELETE", path, json={"expected_revision": 1}, headers=headers(csrf)
        ).status_code
        == 409
    )
    deletion = client.request("DELETE", path, json={"expected_revision": 2}, headers=headers(csrf))
    assert deletion.status_code == 200, deletion.text
    assert not client.get(path).json()["archived"]
    delete_run = deletion.json()["run_id"]
    execute(client, reviewer, delete_run)
    csrf = login(client, owner)
    assert client.get(path).json()["archived"]
    assert client.get("/api/v1/workspace/customers?q=Updated").json()["total"] == 0
    assert client.get("/api/v1/workspace/customers?q=Updated&archived=true").json()["total"] == 1
    for historical_run in (run_id, update_run, delete_run):
        assert client.get(f"/api/v1/runs/{historical_run}/report").json()["verification_passed"]
    assert (
        client.patch(
            path, json={**update, "expected_revision": 3}, headers=headers(csrf)
        ).status_code
        == 409
    )

    async def inspect() -> None:
        async with database.session_factory() as db:
            row = await db.get(Customer, UUID(customer["id"]))
            assert row is not None and row.archived and row.revision == 3
            receipts = list(
                await db.scalars(select(ToolReceipt).where(ToolReceipt.record_id == row.id))
            )
            assert len(receipts) == 3

    run_db(inspect())
    login(client, outsider)
    assert client.get(path).status_code == 404
    assert client.get("/api/v1/workspace/customers?archived=true").json()["total"] == 0


def test_task_delete_is_approved_revision_bound_and_keeps_the_row(
    client: TestClient, workspace_users: tuple[str, str, str, UUID]
) -> None:
    owner, reviewer, outsider, customer_id = workspace_users
    csrf = login(client, owner)
    path = f"/api/v1/workspace/customers/{customer_id}"
    values = {
        "title": "Synthetic checklist",
        "description": "",
        "due_date": None,
        "status": "TODO",
        "completion_note": "",
    }
    task_body = {
        "customer_id": str(customer_id),
        "task_id": None,
        "expected_revision": 0,
        "task": values,
    }
    proposed = client.post(path + "/task-changes", json=task_body, headers=headers(csrf))
    assert proposed.status_code == 200, proposed.text
    create_run = proposed.json()["run_id"]
    execute(client, reviewer, create_run)
    csrf = login(client, owner)
    task = client.get(path + "/tasks").json()[0]
    task_path = path + f"/tasks/{task['id']}"
    assert (
        client.request(
            "DELETE", task_path, json={"expected_revision": 2}, headers=headers(csrf)
        ).status_code
        == 409
    )
    proposed = client.request(
        "DELETE", task_path, json={"expected_revision": 1}, headers=headers(csrf)
    )
    assert proposed.status_code == 200, proposed.text
    delete_run = proposed.json()["run_id"]
    assert len(client.get(path + "/tasks").json()) == 1
    execute(client, reviewer, delete_run)
    csrf = login(client, owner)
    assert client.get(path + "/tasks").json() == []
    assert client.get(path).json()["open_tasks"] == 0
    assert client.get(f"/api/v1/runs/{create_run}/report").json()["verification_passed"]
    assert client.get(f"/api/v1/runs/{delete_run}/report").json()["verification_passed"]
    resurrect = {**task_body, "task_id": task["id"], "expected_revision": 2}
    assert (
        client.post(path + "/task-changes", json=resurrect, headers=headers(csrf)).status_code
        == 409
    )

    async def inspect() -> None:
        async with database.session_factory() as db:
            row = await db.get(OnboardingTask, UUID(task["id"]))
            assert row is not None and row.archived and row.revision == 2

    run_db(inspect())
    outsider_csrf = login(client, outsider)
    assert (
        client.request(
            "DELETE", task_path, json={"expected_revision": 2}, headers=headers(outsider_csrf)
        ).status_code
        == 404
    )


def test_crud_rejects_unconfirmed_real_data_and_unauthorized_mutations(
    client: TestClient, workspace_users: tuple[str, str, str, UUID]
) -> None:
    owner, reviewer, outsider, customer_id = workspace_users
    csrf = login(client, owner)
    path = f"/api/v1/workspace/customers/{customer_id}"
    body = {
        "submission_id": str(uuid4()),
        "company_name": "Synthetic Example",
        "contact_name": "Demo Contact",
        "contact_email": "contact@example.test",
        "consent_confirmed": True,
        "synthetic_confirmed": True,
    }
    for change in (
        {"contact_email": "real@example.com"},
        {"consent_confirmed": False},
        {"synthetic_confirmed": False},
    ):
        assert (
            client.post(
                "/api/v1/workspace/customers", json={**body, **change}, headers=headers(csrf)
            ).status_code
            == 422
        )
    assert client.post("/api/v1/workspace/customers", json=body).status_code == 403
    assert client.request("DELETE", path, json={"expected_revision": 1}).status_code == 403
    foreign_csrf = login(client, outsider)
    assert (
        client.request(
            "DELETE", path, json={"expected_revision": 1}, headers=headers(foreign_csrf)
        ).status_code
        == 404
    )
    reviewer_csrf = login(client, reviewer)
    assert (
        client.post(
            "/api/v1/workspace/customers", json=body, headers=headers(reviewer_csrf)
        ).status_code
        == 403
    )
    assert (
        client.request(
            "DELETE", path, json={"expected_revision": 1}, headers=headers(reviewer_csrf)
        ).status_code
        == 403
    )
