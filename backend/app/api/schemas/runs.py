"""Run creation contracts for private, fixture-only replay planning."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.agent.state import AgentRunStatus


class ReplayRunCreateRequest(BaseModel):
    """Select one packaged synthetic fixture; callers cannot provide arbitrary planner input."""

    model_config = ConfigDict(extra="forbid")

    fixture_id: Literal["acme_onboarding", "northstar_onboarding"]


class ReplayRunCreateResponse(BaseModel):
    """Created replay run metadata; callers fetch the exact plan through the preview route."""

    model_config = ConfigDict(extra="forbid")

    run_id: UUID
    status: AgentRunStatus
    mode: Literal["replay"]
    fixture_id: Literal["acme_onboarding", "northstar_onboarding"]
    plan_version: int | None
    failure_code: str | None
