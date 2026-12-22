"""Shared private intake contract with server-resolved template metadata."""

from typing import Literal
from uuid import UUID

from pydantic import Field

from app.schemas.planning import OnboardingInput
from app.schemas.workspace import CustomerProfile


class WorkspaceIntake(OnboardingInput):
    synthetic_confirmed: Literal[True]
    template_id: str = Field(default="standard", max_length=64)
    profile: CustomerProfile = Field(default_factory=CustomerProfile)
    follow_up_run_id: UUID | None = None
