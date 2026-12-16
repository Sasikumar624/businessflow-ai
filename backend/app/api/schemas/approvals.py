"""Exact plan preview and human decision API contracts."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.planning import ProposedPlan


class PlanPreview(BaseModel):
    """Immutable plan content presented for a version-bound decision."""

    model_config = ConfigDict(extra="forbid")

    run_id: UUID
    plan_version: int = Field(gt=0)
    plan_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    normalized_request: dict[str, object]
    plan: ProposedPlan
    mode: Literal["live", "replay"]
    model: str | None
    prompt_version: str | None


class ApprovalDecisionRequest(BaseModel):
    """Client must echo the exact version and digest that it reviewed."""

    model_config = ConfigDict(extra="forbid")

    plan_version: int = Field(gt=0)
    plan_hash: str = Field(pattern=r"^[a-f0-9]{64}$")


class ApprovalDecisionResponse(BaseModel):
    """Persisted human decision; this endpoint does not execute tools."""

    run_id: UUID
    plan_version: int
    plan_hash: str
    decision: Literal["APPROVED", "REJECTED"]
    decided_at: datetime
    simulated: bool = False


class ApprovalResumeResponse(BaseModel):
    """Resume acknowledgement that explicitly reports execution has not started."""

    run_id: UUID
    plan_version: int
    plan_hash: str
    approval_id: UUID
    status: Literal["WAITING_APPROVAL"]
    approval_committed: Literal[True]
    execution_started: Literal[False]
