"""Shared private intake contract with server-resolved template metadata."""

from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.planning import CompanyName, ContactName, Email, OnboardingInput, RequestText
from app.schemas.workspace import CustomerProfile


class WorkspaceIntake(OnboardingInput):
    submission_id: UUID = Field(default_factory=uuid4)
    synthetic_confirmed: Literal[True]
    template_id: str = Field(default="standard", max_length=64)
    profile: CustomerProfile = Field(default_factory=CustomerProfile)
    follow_up_run_id: UUID | None = None


class IntakeCorrection(BaseModel):
    """Only contact/instruction fields are editable; context comes from saved evidence."""

    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=1)
    company_name: CompanyName | None = None
    contact_name: ContactName | None = None
    contact_email: Email | None = None
    request_text: RequestText | None = None
    consent_confirmed: Literal[True]
    synthetic_confirmed: Literal[True]


class ClarificationView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: UUID
    status: str
    plan_version: int
    intake: OnboardingInput
    missing_fields: list[str]
    clarification_code: str | None
    failure_code: str | None
    can_correct: bool
