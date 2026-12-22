"""Run creation contracts for private, fixture-only replay planning."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.agent.state import AgentRunStatus
from app.schemas.planning import OnboardingInput


class LiveRunRequest(OnboardingInput):
    """Private synthetic intake; consent is still independently assessed by policy."""

    synthetic_confirmed: Literal[True]


class LiveRunResponse(BaseModel):
    run_id: UUID
    status: AgentRunStatus
    mode: Literal["live", "replay"] = "live"
    plan_version: int | None
    failure_code: str | None
    missing_fields: list[str]


class ReplayRunCreateRequest(BaseModel):
    """Select one packaged synthetic fixture; callers cannot provide arbitrary planner input."""

    model_config = ConfigDict(extra="forbid")

    fixture_id: Literal["acme_onboarding", "northstar_onboarding"]
    consent_confirmed: Literal[True]


class ReplayRunReplanRequest(ReplayRunCreateRequest):
    """Replace a pending replay request with one explicitly selected fixture."""


class ReplayRunCreateResponse(BaseModel):
    """Created replay run metadata; callers fetch the exact plan through the preview route."""

    model_config = ConfigDict(extra="forbid")

    run_id: UUID
    status: AgentRunStatus
    mode: Literal["replay"]
    fixture_id: Literal["acme_onboarding", "northstar_onboarding"]
    plan_version: int | None
    failure_code: str | None


class ReplayRunReplanResponse(ReplayRunCreateResponse):
    """New pending plan metadata after an authorized fixture correction."""


class RunListItem(BaseModel):
    """Session-scoped run summary without private plan contents."""

    model_config = ConfigDict(extra="forbid")

    run_id: UUID
    status: AgentRunStatus
    mode: Literal["live", "replay", "local"]
    created_at: datetime
    plan_version: int | None
    failure_code: str | None


class RunListResponse(BaseModel):
    """Bounded page of runs visible to the current authenticated role."""

    model_config = ConfigDict(extra="forbid")

    items: list[RunListItem]
    limit: int
    offset: int
