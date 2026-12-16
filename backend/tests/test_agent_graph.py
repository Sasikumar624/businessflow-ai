"""Graph routing tests using synthetic inputs and an injected provider result."""

import asyncio
from uuid import uuid4

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.agent.graph import build_planning_graph
from app.llm.base import ProviderResult
from app.llm.errors import ReplayFixtureMismatchError
from app.llm.replay import ReplayPlanner
from app.schemas.planning import NormalizedRequest


def _state(scope_id: str, **onboarding_input: object) -> dict[str, object]:
    return {
        "run_id": str(uuid4()),
        "session_id": str(uuid4()),
        "scope_id": scope_id,
        "status": "QUEUED",
        "onboarding_input": onboarding_input,
        "plan_version": 1,
    }


def _request() -> NormalizedRequest:
    return NormalizedRequest(
        company_name="Acme Ltd",
        contact_name="Priya Sharma",
        contact_email="priya@acme.test",
        consent_confirmed=True,
        requested_actions=["create_customer", "upsert_crm", "draft_welcome_email"],
    )


def test_valid_replay_graph_stops_at_waiting_approval_without_execution() -> None:
    scope_id = uuid4()
    request = _request()
    result = ReplayPlanner().plan(request, fixture_id="acme_onboarding")
    calls = 0

    async def planner(normalized: NormalizedRequest) -> ProviderResult:
        nonlocal calls
        calls += 1
        assert normalized == request
        return result

    async def no_duplicate(scope: object, email: str) -> bool:
        assert scope == scope_id
        assert email == "priya@acme.test"
        return False

    graph = build_planning_graph(
        expected_scope_id=scope_id,
        expected_mode="replay",
        duplicate_email_lookup=no_duplicate,
        planner=planner,
        checkpointer=InMemorySaver(),
    )
    state = _state(scope_id=str(scope_id), **request.model_dump(mode="json"))
    config = {"configurable": {"thread_id": state["run_id"]}}
    output = asyncio.run(graph.ainvoke(state, config=config))

    assert output["status"] == "WAITING_APPROVAL"
    assert output["plan_version"] == 1
    assert output["mode"] == "replay"
    assert output["fixture_id"] == "acme_onboarding"
    assert calls == 1
    assert "customer_id" not in output
    checkpoint = asyncio.run(graph.aget_state(config))
    assert checkpoint.next == ("approval",)
    assert checkpoint.tasks[0].interrupts[0].value["plan_hash"] == output["plan_hash"]

    resumed = asyncio.run(
        graph.ainvoke(
            Command(
                resume={
                    "run_id": output["run_id"],
                    "plan_version": output["plan_version"],
                    "plan_hash": output["plan_hash"],
                    "approval_id": str(uuid4()),
                    "decision": "APPROVED",
                }
            ),
            config=config,
        )
    )
    assert resumed["status"] == "WAITING_APPROVAL"
    assert resumed["approval_committed"] is True
    assert resumed["approval_id"]
    assert calls == 1


def test_missing_consent_routes_to_needs_input_without_planning() -> None:
    scope_id = uuid4()

    async def planner(normalized: NormalizedRequest) -> ProviderResult:
        raise AssertionError("planner must not run for incomplete input")

    async def no_duplicate(scope: object, email: str) -> bool:
        return False

    graph = build_planning_graph(
        expected_scope_id=scope_id,
        expected_mode="replay",
        duplicate_email_lookup=no_duplicate,
        planner=planner,
    )
    request = _request().model_copy(update={"consent_confirmed": False})
    output = asyncio.run(graph.ainvoke(_state(str(scope_id), **request.model_dump(mode="json"))))

    assert output["status"] == "NEEDS_INPUT"
    assert output["missing_fields"] == ["consent_confirmed"]
    assert output.get("plan") is None


def test_duplicate_email_routes_to_needs_input_without_planning() -> None:
    scope_id = uuid4()

    async def planner(normalized: NormalizedRequest) -> ProviderResult:
        raise AssertionError("planner must not run for a duplicate")

    async def duplicate(scope: object, email: str) -> bool:
        return True

    graph = build_planning_graph(
        expected_scope_id=scope_id,
        expected_mode="replay",
        duplicate_email_lookup=duplicate,
        planner=planner,
    )
    output = asyncio.run(graph.ainvoke(_state(str(scope_id), **_request().model_dump(mode="json"))))

    assert output["status"] == "NEEDS_INPUT"
    assert output["clarification_code"] == "duplicate_email"
    assert output["missing_fields"] == ["contact_email"]


def test_replay_planning_error_routes_to_failed_without_fallback() -> None:
    scope_id = uuid4()

    async def planner(normalized: NormalizedRequest) -> ProviderResult:
        raise ReplayFixtureMismatchError("fixture does not match the request")

    async def no_duplicate(scope: object, email: str) -> bool:
        return False

    graph = build_planning_graph(
        expected_scope_id=scope_id,
        expected_mode="replay",
        duplicate_email_lookup=no_duplicate,
        planner=planner,
    )
    output = asyncio.run(graph.ainvoke(_state(str(scope_id), **_request().model_dump(mode="json"))))

    assert output["status"] == "FAILED"
    assert output["failure_stage"] == "plan"
    assert output["failure_code"] == "replay_fixture_mismatch"
    assert output.get("mode") is None


def test_scope_mismatch_fails_before_duplicate_lookup() -> None:
    scope_id = uuid4()

    async def planner(normalized: NormalizedRequest) -> ProviderResult:
        raise AssertionError("planner must not run for an untrusted scope")

    async def no_duplicate(scope: object, email: str) -> bool:
        raise AssertionError("duplicate lookup must not run for an untrusted scope")

    graph = build_planning_graph(
        expected_scope_id=scope_id,
        expected_mode="replay",
        duplicate_email_lookup=no_duplicate,
        planner=planner,
    )
    output = asyncio.run(graph.ainvoke(_state(str(uuid4()), **_request().model_dump(mode="json"))))

    assert output["status"] == "FAILED"
    assert output["failure_code"] == "scope_mismatch"


def test_natural_language_graph_extracts_only_explicit_fields() -> None:
    scope_id = uuid4()
    expected = _request()
    result = ReplayPlanner().plan(expected, fixture_id="acme_onboarding")

    async def planner(normalized: NormalizedRequest) -> ProviderResult:
        assert normalized.company_name == "Acme Ltd"
        assert normalized.contact_name == "Priya Sharma"
        assert normalized.contact_email == "priya@acme.test"
        assert normalized.consent_confirmed is True
        return result

    async def no_duplicate(scope: object, email: str) -> bool:
        return False

    graph = build_planning_graph(
        expected_scope_id=scope_id,
        expected_mode="replay",
        duplicate_email_lookup=no_duplicate,
        planner=planner,
        checkpointer=InMemorySaver(),
    )
    state = _state(
        str(scope_id),
        request_text=("Onboard Acme Ltd. Our contact is Priya Sharma at priya@acme.test."),
        consent_confirmed=True,
    )
    output = asyncio.run(
        graph.ainvoke(
            state,
            config={"configurable": {"thread_id": state["run_id"]}},
        )
    )

    assert output["status"] == "WAITING_APPROVAL"
    assert output["normalized_request"]["consent_confirmed"] is True


def test_graph_rejects_provider_mode_mismatch() -> None:
    scope_id = uuid4()
    request = _request()
    replay_result = ReplayPlanner().plan(request, fixture_id="acme_onboarding")
    wrong_mode = ProviderResult(
        mode="live",
        plan=replay_result.plan,
        model="synthetic-mismatch",
        prompt_version=replay_result.prompt_version,
        latency_ms=0,
        input_tokens=None,
        output_tokens=None,
    )

    async def planner(normalized: NormalizedRequest) -> ProviderResult:
        return wrong_mode

    async def no_duplicate(scope: object, email: str) -> bool:
        return False

    graph = build_planning_graph(
        expected_scope_id=scope_id,
        expected_mode="replay",
        duplicate_email_lookup=no_duplicate,
        planner=planner,
    )
    output = asyncio.run(graph.ainvoke(_state(str(scope_id), **request.model_dump(mode="json"))))

    assert output["status"] == "FAILED"
    assert output["failure_stage"] == "plan"
    assert output["failure_code"] == "planner_mode_mismatch"
