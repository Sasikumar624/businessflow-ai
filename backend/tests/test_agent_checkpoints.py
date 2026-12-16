"""PostgreSQL checkpoint setup and restoration tests against the isolated test DB."""

import json
import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

from sqlalchemy.engine import make_url

from app.agent.checkpoints import (
    checkpoint_config,
    invoke_checkpointed_graph,
    open_postgres_checkpointer,
    psycopg_connection_string,
)
from app.agent.graph import build_planning_graph
from app.agent.state import AgentState
from app.llm.base import ProviderResult
from app.llm.replay import ReplayPlanner
from app.schemas.planning import NormalizedRequest
from tests.conftest import run_db, test_database_url


def test_checkpoint_url_preserves_credentials_and_ssl_options() -> None:
    sqlalchemy_url = (
        "postgresql+psycopg://worker:synthetic-password@localhost:5432/"
        "businessflow_ai_test?sslmode=require"
    )

    parsed = make_url(psycopg_connection_string(sqlalchemy_url))

    assert parsed.drivername == "postgresql"
    assert parsed.username == "worker"
    assert parsed.password == "synthetic-password"
    assert parsed.query["sslmode"] == "require"


def test_checkpoint_restores_plan_after_reopening_saver() -> None:
    run_id = uuid4()
    session_id = uuid4()
    scope_id = uuid4()
    request = NormalizedRequest(
        company_name="Acme Ltd",
        contact_name="Priya Sharma",
        contact_email="priya@acme.test",
        consent_confirmed=True,
        requested_actions=["create_customer", "upsert_crm", "draft_welcome_email"],
    )
    provider_result = ReplayPlanner().plan(request, fixture_id="acme_onboarding")
    initial: AgentState = {
        "run_id": str(run_id),
        "session_id": str(session_id),
        "scope_id": str(scope_id),
        "status": "QUEUED",
        "onboarding_input": request.model_dump(mode="json"),
        "plan_version": 4,
    }

    async def no_duplicate(check_scope: object, email: str) -> bool:
        assert check_scope == scope_id
        return False

    async def planner(normalized: NormalizedRequest) -> ProviderResult:
        assert normalized == request
        return provider_result

    test_url = test_database_url

    async def write_checkpoint() -> AgentState:
        async with open_postgres_checkpointer(test_url) as saver:
            await saver.setup()
            first_graph = build_planning_graph(
                expected_scope_id=scope_id,
                expected_mode="replay",
                duplicate_email_lookup=no_duplicate,
                planner=planner,
                checkpointer=saver,
            )
            return await invoke_checkpointed_graph(first_graph, initial)

    result = run_db(write_checkpoint())

    async def reopen_checkpoint() -> AgentState:
        thread = checkpoint_config(run_id)
        async with open_postgres_checkpointer(test_url) as restarted_saver:
            await restarted_saver.setup()
            restarted_graph = build_planning_graph(
                expected_scope_id=scope_id,
                expected_mode="replay",
                duplicate_email_lookup=no_duplicate,
                planner=planner,
                checkpointer=restarted_saver,
            )
            snapshot = await restarted_graph.aget_state(thread)
            restored = snapshot.values
            assert restored
            await restarted_saver.adelete_thread(str(run_id))
            return restored

    restored = run_db(reopen_checkpoint())

    assert result["status"] == "WAITING_APPROVAL"
    assert result["plan_version"] == 4
    assert result["plan_hash"] == restored["plan_hash"]
    assert len(result["plan_hash"]) == 64
    assert restored["run_id"] == str(run_id)
    assert restored["plan"] == result["plan"]
    assert restored["model"] == "recorded-fixture"
    assert restored["prompt_version"] == "planner_v1"
    assert restored["mode"] == "replay"


def test_checkpoint_plan_survives_a_separate_python_process() -> None:
    run_id, session_id, scope_id = (uuid4() for _ in range(3))
    worker = [sys.executable, "-m", "tests.checkpoint_process_worker"]
    environment = os.environ.copy()
    environment["DATABASE_URL"] = test_database_url
    environment["APP_ENV"] = "test"
    environment["DATABASE_TARGET"] = "test"

    def invoke_worker(action: str) -> dict[str, object]:
        completed = subprocess.run(
            [*worker, action, str(run_id), str(session_id), str(scope_id)],
            cwd=Path(__file__).resolve().parents[1],
            env=environment,
            capture_output=True,
            check=False,
            text=True,
            timeout=30,
        )
        assert completed.returncode == 0, f"checkpoint worker failed ({action})"
        return json.loads(completed.stdout.strip().splitlines()[-1])

    written = invoke_worker("write")
    restored = invoke_worker("read")

    async def cleanup() -> None:
        async with open_postgres_checkpointer(test_database_url) as saver:
            await saver.adelete_thread(str(run_id))

    run_db(cleanup())

    assert written["status"] == "WAITING_APPROVAL"
    assert restored == written
