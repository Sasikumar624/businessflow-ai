"""Build the deterministic prepare/plan/validate onboarding graph."""

import hashlib
import json
from collections.abc import Awaitable, Callable
from typing import Literal
from uuid import UUID

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import interrupt
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.agent.state import AgentState
from app.core.logging import emit_event
from app.llm.base import ProviderResult
from app.llm.errors import PlannerError
from app.schemas.planning import NormalizedRequest, OnboardingInput
from app.services.policy import (
    DuplicateEmailLookup,
    assess_onboarding_request,
    parse_natural_language_request,
    validate_plan_semantics,
)

PlanOperation = Callable[[NormalizedRequest], Awaitable[ProviderResult]]


def build_planning_graph(
    *,
    expected_scope_id: UUID,
    expected_mode: Literal["live", "replay"],
    duplicate_email_lookup: DuplicateEmailLookup,
    planner: PlanOperation,
    checkpointer: BaseCheckpointSaver[str] | None = None,
) -> CompiledStateGraph[AgentState, None, AgentState, AgentState]:
    """Create one in-process graph bound to trusted lookup/planner dependencies.

    It checkpoints at the durable approval interrupt and never performs business writes.
    A persistent saver is passed by the run service after its schema is initialized.
    """

    async def prepare(state: AgentState) -> dict[str, object]:
        state_update: dict[str, object] = {
            "status": "PLANNING",
            "failure_stage": None,
            "failure_code": None,
        }
        try:
            UUID(state["run_id"])
            UUID(state["session_id"])
        except ValueError:
            return _failed("prepare", "state_invalid")
        if state["plan_version"] < 1:
            return _failed("prepare", "state_invalid")
        if state["scope_id"] != str(expected_scope_id):
            return _failed("prepare", "scope_mismatch")
        if state["onboarding_input"].get("change") is not None:
            try:
                change_request = NormalizedRequest.model_validate(state["onboarding_input"])
            except ValidationError:
                return _failed("prepare", "input_invalid")
            return {**state_update, "normalized_request": change_request.model_dump(mode="json")}
        try:
            intake = OnboardingInput.model_validate(state["onboarding_input"])
        except ValidationError:
            return _failed("prepare", "input_invalid")

        if intake.request_text:
            try:
                extracted = parse_natural_language_request(
                    intake.request_text,
                    consent_confirmed=intake.consent_confirmed,
                    requested_actions=intake.requested_actions,
                )
            except ValueError:
                return _failed("prepare", "input_invalid")
            conflicts = [
                field
                for field in ("company_name", "contact_name", "contact_email")
                if getattr(intake, field) is not None
                and getattr(extracted, field) is not None
                and getattr(intake, field) != getattr(extracted, field)
            ]
            if conflicts:
                return {
                    **state_update,
                    "status": "NEEDS_INPUT",
                    "missing_fields": conflicts,
                    "clarification_code": "conflicting_input",
                }
            intake = intake.model_copy(
                update={
                    field: getattr(intake, field) or getattr(extracted, field)
                    for field in ("company_name", "contact_name", "contact_email")
                }
            )

        try:
            assessment = await assess_onboarding_request(
                intake,
                scope_id=expected_scope_id,
                duplicate_email_lookup=duplicate_email_lookup,
            )
        except SQLAlchemyError:
            return _failed("prepare", "duplicate_lookup_unavailable")
        if assessment.status == "NEEDS_INPUT":
            return {
                **state_update,
                "status": "NEEDS_INPUT",
                "missing_fields": list(assessment.missing_fields),
                "clarification_code": assessment.reason,
            }
        assert assessment.normalized_request is not None
        return {
            **state_update,
            "normalized_request": assessment.normalized_request.model_dump(mode="json"),
            "missing_fields": [],
            "clarification_code": None,
        }

    async def plan(state: AgentState) -> dict[str, object]:
        try:
            request = NormalizedRequest.model_validate(state["normalized_request"])
            result = await planner(request)
        except PlannerError as error:
            emit_event(
                "planner_failed", run_id=state["run_id"], error_code=error.code, mode=expected_mode
            )
            return _failed("plan", error.code)
        except ValidationError:
            return _failed("plan", "normalized_request_invalid")
        except SQLAlchemyError:
            return _failed("plan", "planner_dependency_unavailable")
        if result.mode != expected_mode:
            return _failed("plan", "planner_mode_mismatch")
        emit_event(
            "planner_result",
            run_id=state["run_id"],
            mode=result.mode,
            model=result.model,
            prompt_version=result.prompt_version,
            latency_ms=result.latency_ms,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
        )
        return {
            "status": "PLANNING",
            "plan": result.plan.model_dump(mode="json"),
            "mode": result.mode,
            "model": result.model,
            "prompt_version": result.prompt_version,
            "fixture_id": result.fixture_id,
            "failure_stage": None,
            "failure_code": None,
        }

    def validate(state: AgentState) -> dict[str, object]:
        try:
            request = NormalizedRequest.model_validate(state["normalized_request"])
            from app.schemas.planning import ProposedPlan

            proposed_plan = ProposedPlan.model_validate(state["plan"])
            validate_plan_semantics(request, proposed_plan)
        except (PlannerError, ValidationError):
            return _failed("validate", "plan_invalid")
        return {
            "status": "WAITING_APPROVAL",
            "plan_hash": canonical_plan_hash(
                run_id=state["run_id"],
                plan_version=state["plan_version"],
                normalized_request=request.model_dump(mode="json"),
                plan=proposed_plan.model_dump(mode="json"),
            ),
            "failure_stage": None,
            "failure_code": None,
        }

    def route_after_prepare(state: AgentState) -> Literal["plan", "end"]:
        return "plan" if state["status"] == "PLANNING" else "end"

    def route_after_plan(state: AgentState) -> Literal["validate", "end"]:
        return "validate" if state["status"] == "PLANNING" else "end"

    def approval(state: AgentState) -> dict[str, object]:
        """Persist an interrupt until the service supplies a committed approval reference."""
        decision = interrupt(
            {
                "run_id": state["run_id"],
                "plan_version": state["plan_version"],
                "plan_hash": state.get("plan_hash"),
            }
        )
        if not isinstance(decision, dict):
            return _failed("validate", "approval_reference_invalid")
        approval_id = decision.get("approval_id")
        if (
            decision.get("run_id") != state["run_id"]
            or decision.get("plan_version") != state["plan_version"]
            or decision.get("plan_hash") != state.get("plan_hash")
            or decision.get("decision") != "APPROVED"
            or not isinstance(approval_id, str)
        ):
            return _failed("validate", "approval_reference_invalid")
        try:
            UUID(approval_id)
        except ValueError:
            return _failed("validate", "approval_reference_invalid")
        return {"approval_id": approval_id, "approval_committed": True}

    builder = StateGraph(AgentState)
    builder.add_node("prepare", prepare)
    builder.add_node("plan", plan)
    builder.add_node("validate", validate)
    builder.add_node("approval", approval)
    builder.add_edge(START, "prepare")
    builder.add_conditional_edges("prepare", route_after_prepare, {"plan": "plan", "end": END})
    builder.add_conditional_edges("plan", route_after_plan, {"validate": "validate", "end": END})
    builder.add_edge("validate", "approval")
    builder.add_edge("approval", END)
    return builder.compile(checkpointer=checkpointer)


def canonical_plan_hash(
    *,
    run_id: str,
    plan_version: int,
    normalized_request: dict[str, object],
    plan: dict[str, object],
) -> str:
    """Hash the run, version, consent-bound request and ordered proposed plan."""
    canonical_value = {
        "run_id": run_id,
        "plan_version": plan_version,
        "normalized_request": normalized_request,
        "plan": plan,
    }
    canonical_json = json.dumps(
        canonical_value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()


def _failed(stage: Literal["prepare", "plan", "validate"], code: str) -> dict[str, object]:
    """Return a stable, sanitized failure transition for a graph node."""
    return {"status": "FAILED", "failure_stage": stage, "failure_code": code}
