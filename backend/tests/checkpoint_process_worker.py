"""Write or read one synthetic checkpoint in a separate Python process."""

import argparse
import asyncio
import json
import os
import sys
from uuid import UUID

from app.agent.checkpoints import (
    checkpoint_config,
    invoke_checkpointed_graph,
    open_postgres_checkpointer,
)
from app.agent.graph import build_planning_graph
from app.agent.state import AgentState
from app.llm.base import ProviderResult
from app.llm.replay import ReplayPlanner
from app.schemas.planning import NormalizedRequest


async def _run(action: str, run_id: UUID, session_id: UUID, scope_id: UUID) -> None:
    database_url = os.environ["DATABASE_URL"]
    request = NormalizedRequest(
        company_name="Acme Ltd",
        contact_name="Priya Sharma",
        contact_email="priya@acme.test",
        consent_confirmed=True,
        requested_actions=["create_customer", "upsert_crm", "draft_welcome_email"],
    )

    async def no_duplicate(lookup_scope: UUID, email: str) -> bool:
        return False

    async def planner(normalized: NormalizedRequest) -> ProviderResult:
        return ReplayPlanner().plan(normalized, fixture_id="acme_onboarding")

    async with open_postgres_checkpointer(database_url) as saver:
        await saver.setup()
        graph = build_planning_graph(
            expected_scope_id=scope_id,
            expected_mode="replay",
            duplicate_email_lookup=no_duplicate,
            planner=planner,
            checkpointer=saver,
        )
        if action == "write":
            initial: AgentState = {
                "run_id": str(run_id),
                "session_id": str(session_id),
                "scope_id": str(scope_id),
                "status": "QUEUED",
                "onboarding_input": request.model_dump(mode="json"),
                "plan_version": 1,
            }
            state = await invoke_checkpointed_graph(graph, initial)
        else:
            snapshot = await graph.aget_state(checkpoint_config(run_id))
            state = snapshot.values
            if not state:
                raise RuntimeError("The requested checkpoint was not found")
        print(
            json.dumps(
                {
                    "run_id": state["run_id"],
                    "session_id": state["session_id"],
                    "scope_id": state["scope_id"],
                    "status": state["status"],
                    "plan_version": state["plan_version"],
                    "plan_hash": state.get("plan_hash"),
                    "mode": state.get("mode"),
                    "model": state.get("model"),
                    "prompt_version": state.get("prompt_version"),
                },
                sort_keys=True,
            )
        )


def main() -> None:
    """Run one isolated worker operation and emit only synthetic state metadata."""
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("write", "read"))
    parser.add_argument("run_id", type=UUID)
    parser.add_argument("session_id", type=UUID)
    parser.add_argument("scope_id", type=UUID)
    args = parser.parse_args()
    if sys.platform == "win32":
        asyncio.run(
            _run(args.action, args.run_id, args.session_id, args.scope_id),
            loop_factory=asyncio.SelectorEventLoop,
        )
    else:
        asyncio.run(_run(args.action, args.run_id, args.session_id, args.scope_id))


if __name__ == "__main__":
    main()
