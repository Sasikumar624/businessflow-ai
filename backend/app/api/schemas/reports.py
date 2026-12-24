"""Typed response contracts for verified execution and audit history."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class EffectCounts(BaseModel):
    """Counts of verified synthetic sandbox records."""

    customers_created: int = Field(ge=0)
    crm_records_written: int = Field(ge=0)
    email_drafts_created: int = Field(ge=0)
    emails_sent: Literal[0] = 0


class StepAttemptReport(BaseModel):
    step_id: str
    cycle: int
    attempt_number: int
    outcome: str
    error_code: str | None
    started_at: datetime
    finished_at: datetime | None


class StepReceiptReport(BaseModel):
    receipt_id: UUID
    record_table: str
    record_id: UUID
    committed_at: datetime
    verified: bool


class StepProgressReport(BaseModel):
    step_id: str
    tool: str
    state: Literal["PENDING", "IN_PROGRESS", "SUCCEEDED", "FAILED", "UNKNOWN"]
    attempts: list[StepAttemptReport]
    receipt: StepReceiptReport | None


class RunReport(BaseModel):
    """Deterministic status derived from stored receipts and current business rows."""

    model_config = ConfigDict(extra="forbid")

    run_id: UUID
    status: Literal[
        "QUEUED",
        "PLANNING",
        "NEEDS_INPUT",
        "WAITING_APPROVAL",
        "EXECUTING",
        "COMPLETED",
        "REJECTED",
        "FAILED",
    ]
    mode: Literal["live", "replay"]
    verification_passed: bool
    effects: EffectCounts
    receipt_count: int = Field(ge=0)
    attempt_count: int = Field(ge=0)
    failure_code: str | None
    plan_version: int | None = None
    plan_hash: str | None = None
    resume_eligible: bool = False
    steps: list[StepProgressReport] = Field(default_factory=list)


class AuditEventResponse(BaseModel):
    """Sanitized event fields; event metadata never includes credentials or request text."""

    id: UUID
    event_type: str
    metadata: dict[str, object]
    created_at: datetime
