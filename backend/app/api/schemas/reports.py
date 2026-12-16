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


class AuditEventResponse(BaseModel):
    """Sanitized event fields; event metadata never includes credentials or request text."""

    id: UUID
    event_type: str
    metadata: dict[str, object]
    created_at: datetime
