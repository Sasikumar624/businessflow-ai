"""Serializable state exchanged by onboarding graph nodes."""

from typing import Literal, NotRequired, TypedDict

AgentRunStatus = Literal[
    "QUEUED",
    "PLANNING",
    "NEEDS_INPUT",
    "WAITING_APPROVAL",
    "EXECUTING",
    "COMPLETED",
    "REJECTED",
    "FAILED",
]


class AgentState(TypedDict):
    """JSON-compatible workflow cursor; it holds no clients, sessions, or credentials."""

    run_id: str
    session_id: str
    scope_id: str
    status: AgentRunStatus
    onboarding_input: dict[str, object]
    plan_version: int
    normalized_request: NotRequired[dict[str, object] | None]
    plan: NotRequired[dict[str, object] | None]
    plan_hash: NotRequired[str | None]
    approval_id: NotRequired[str | None]
    approval_committed: NotRequired[bool]
    missing_fields: NotRequired[list[str]]
    clarification_code: NotRequired[str | None]
    mode: NotRequired[Literal["live", "replay"] | None]
    model: NotRequired[str | None]
    prompt_version: NotRequired[str | None]
    fixture_id: NotRequired[str | None]
    failure_stage: NotRequired[str | None]
    failure_code: NotRequired[str | None]
