"""Typed contracts for trusted MCP invocation metadata and receipts."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ToolInvocation(BaseModel):
    """Trusted per-run execution facts supplied by the server-side executor."""

    model_config = ConfigDict(extra="forbid", strict=True)

    run_id: UUID
    plan_version: int = Field(gt=0)
    plan_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    scope_id: UUID
    claim_token: str = Field(min_length=32, max_length=256)
    fencing_counter: int = Field(gt=0)


class ToolReceiptResult(BaseModel):
    """Sanitized confirmation of the exact sandbox row written by a tool."""

    receipt_id: UUID
    idempotency_key: str
    step_id: str
    record_table: str
    record_id: UUID
