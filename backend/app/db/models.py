"""Application persistence models for session-scoped Day 1 runs."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class UserSession(Base):
    """Opaque server-issued session record; authentication is added in D1.4."""

    __tablename__ = "sessions"
    __table_args__ = (
        CheckConstraint("octet_length(token_hash) = 32", name="ck_sessions_token_hash_length"),
        CheckConstraint("mode IN ('replay', 'live', 'local')", name="ck_sessions_mode"),
        CheckConstraint("role IN ('operator', 'approver', 'demo')", name="ck_sessions_role"),
        CheckConstraint(
            "(role = 'demo' AND user_id IS NULL AND mode = 'replay') OR "
            "(role IN ('operator', 'approver') AND user_id IS NOT NULL)",
            name="ck_sessions_identity_mode",
        ),
        Index("ix_sessions_expires_at", "expires_at"),
        Index("ix_sessions_user_id", "user_id"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    token_hash: Mapped[bytes] = mapped_column(LargeBinary(32), unique=True, nullable=False)
    user_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="demo")
    scope_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    mode: Mapped[str] = mapped_column(String(16), nullable=False, default="replay")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    runs: Mapped[list["Run"]] = relationship(back_populates="session")
    user: Mapped["User | None"] = relationship(back_populates="sessions")


class User(Base):
    """Private server-provisioned account; clients cannot select their role."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('operator', 'approver')", name="ck_users_role"),
        CheckConstraint("username = lower(btrim(username))", name="ck_users_username_normalized"),
        CheckConstraint("length(password_hash) > 0", name="ck_users_password_hash_nonempty"),
        Index("ix_users_username", "username", unique=True),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    username: Mapped[str] = mapped_column(String(64), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    sessions: Mapped[list[UserSession]] = relationship(back_populates="user")


class Run(Base):
    """Authoritative queued workflow metadata, isolated to one session scope."""

    __tablename__ = "runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('QUEUED', 'PLANNING', 'NEEDS_INPUT', 'WAITING_APPROVAL', "
            "'EXECUTING', 'COMPLETED', 'REJECTED', 'FAILED')",
            name="ck_runs_status",
        ),
        CheckConstraint("mode IN ('replay', 'live', 'local')", name="ck_runs_mode"),
        Index("ix_runs_session_created", "session_id", "created_at"),
        Index("ix_runs_status_created", "status", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    session_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("sessions.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="QUEUED")
    mode: Mapped[str] = mapped_column(String(16), nullable=False, default="replay")
    current_plan_version: Mapped[int | None]
    failure_stage: Mapped[str | None] = mapped_column(String(64))
    failure_code: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    session: Mapped[UserSession] = relationship(back_populates="runs")


class LlmQuotaBucket(Base):
    """Atomic request/token reservations by server-defined quota window."""

    __tablename__ = "llm_quota_buckets"
    __table_args__ = (
        CheckConstraint("request_count >= 0", name="ck_llm_quota_requests_nonnegative"),
        CheckConstraint("reserved_tokens >= 0", name="ck_llm_quota_tokens_nonnegative"),
    )

    bucket_kind: Mapped[str] = mapped_column(String(32), primary_key=True)
    bucket_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    request_count: Mapped[int] = mapped_column(nullable=False, default=0)
    reserved_tokens: Mapped[int] = mapped_column(nullable=False, default=0)


class LlmUsage(Base):
    """Sanitized provider attempt metadata; request text and credentials are excluded."""

    __tablename__ = "llm_usage"
    __table_args__ = (
        CheckConstraint("mode = 'live'", name="ck_llm_usage_live_mode"),
        CheckConstraint("status IN ('SUCCEEDED', 'FAILED')", name="ck_llm_usage_status"),
        Index("ix_llm_usage_created_at", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    session_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    mode: Mapped[str] = mapped_column(String(16), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(64), nullable=False)
    latency_ms: Mapped[int] = mapped_column(nullable=False)
    input_tokens: Mapped[int | None]
    output_tokens: Mapped[int | None]
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class RunPlan(Base):
    """Immutable canonical request and plan snapshot bound to a run version."""

    __tablename__ = "run_plans"
    __table_args__ = (
        CheckConstraint("plan_version > 0", name="ck_run_plans_version_positive"),
        CheckConstraint("octet_length(plan_hash) = 32", name="ck_run_plans_hash_length"),
        UniqueConstraint("run_id", "plan_version", name="uq_run_plans_run_version"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("runs.id", ondelete="RESTRICT"), nullable=False
    )
    plan_version: Mapped[int] = mapped_column(Integer, nullable=False)
    normalized_request: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    plan_json: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    plan_hash: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    mode: Mapped[str] = mapped_column(String(16), nullable=False)
    model: Mapped[str | None] = mapped_column(String(128))
    prompt_version: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Approval(Base):
    """One immutable human decision for a specific run plan version and digest."""

    __tablename__ = "approvals"
    __table_args__ = (
        CheckConstraint("decision IN ('APPROVED', 'REJECTED')", name="ck_approvals_decision"),
        CheckConstraint("octet_length(plan_hash) = 32", name="ck_approvals_hash_length"),
        UniqueConstraint("run_id", "plan_version", name="uq_approvals_run_version"),
        ForeignKeyConstraint(
            ["run_id", "plan_version"],
            ["run_plans.run_id", "run_plans.plan_version"],
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    plan_version: Mapped[int] = mapped_column(Integer, nullable=False)
    plan_hash: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    decision: Mapped[str] = mapped_column(String(16), nullable=False)
    actor_session_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("sessions.id", ondelete="RESTRICT"), nullable=False
    )
    actor_user_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    reason: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    decided_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ExecutionClaim(Base):
    """Database-backed execution lease with monotonic fencing against stale workers."""

    __tablename__ = "execution_claims"
    __table_args__ = (
        CheckConstraint("fencing_counter > 0", name="ck_execution_claims_fence_positive"),
        CheckConstraint(
            "octet_length(owner_token_hash) = 32", name="ck_execution_claims_token_hash_length"
        ),
    )

    run_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("runs.id", ondelete="RESTRICT"), primary_key=True
    )
    owner_token_hash: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    fencing_counter: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    lease_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class Customer(Base):
    """Synthetic onboarding customer isolated to a server-assigned scope."""

    __tablename__ = "customers"
    __table_args__ = (
        CheckConstraint("contact_email = lower(btrim(contact_email))", name="ck_customers_email"),
        UniqueConstraint("scope_id", "contact_email", name="uq_customers_scope_email"),
        Index("ix_customers_scope_created", "scope_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    scope_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    company_name: Mapped[str] = mapped_column(String(120), nullable=False)
    contact_name: Mapped[str] = mapped_column(String(100), nullable=False)
    contact_email: Mapped[str] = mapped_column(String(254), nullable=False)
    profile: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False, default=dict)
    archived: Mapped[bool] = mapped_column(nullable=False, default=False, server_default="false")
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class CrmRecord(Base):
    """Sandbox CRM projection; it has no connection to an external CRM."""

    __tablename__ = "crm_records"
    __table_args__ = (
        CheckConstraint("status IN ('ONBOARDED')", name="ck_crm_records_status"),
        UniqueConstraint("scope_id", "customer_id", name="uq_crm_records_scope_customer"),
        Index("ix_crm_records_scope_updated", "scope_id", "updated_at"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    scope_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    customer_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="ONBOARDED")
    fields: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class EmailOutbox(Base):
    """Persisted welcome email draft; this table has no sending capability."""

    __tablename__ = "email_outbox"
    __table_args__ = (
        CheckConstraint("status = 'DRAFT'", name="ck_email_outbox_draft_only"),
        UniqueConstraint(
            "run_id", "plan_version", "step_id", name="uq_email_outbox_run_version_step"
        ),
        ForeignKeyConstraint(
            ["run_id", "plan_version"],
            ["run_plans.run_id", "run_plans.plan_version"],
            ondelete="RESTRICT",
        ),
        Index("ix_email_outbox_scope_created", "scope_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    scope_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    customer_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False
    )
    run_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    plan_version: Mapped[int] = mapped_column(Integer, nullable=False)
    step_id: Mapped[str] = mapped_column(String(64), nullable=False)
    recipient: Mapped[str] = mapped_column(String(254), nullable=False)
    subject: Mapped[str] = mapped_column(String(160), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="DRAFT")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class StepAttempt(Base):
    """Durable bounded-attempt history for one immutable tool step and retry cycle."""

    __tablename__ = "step_attempts"
    __table_args__ = (
        CheckConstraint("cycle >= 1", name="ck_step_attempts_cycle_positive"),
        CheckConstraint("attempt_number BETWEEN 1 AND 3", name="ck_step_attempts_number_bounded"),
        CheckConstraint(
            "outcome IN ('STARTED', 'SUCCEEDED', 'FAILED', 'TIMED_OUT')",
            name="ck_step_attempts_outcome",
        ),
        UniqueConstraint(
            "run_id",
            "plan_version",
            "step_id",
            "cycle",
            "attempt_number",
            name="uq_step_attempts_run_step_cycle_number",
        ),
        ForeignKeyConstraint(
            ["run_id", "plan_version"],
            ["run_plans.run_id", "run_plans.plan_version"],
            ondelete="RESTRICT",
        ),
        Index("ix_step_attempts_run_started", "run_id", "started_at"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    plan_version: Mapped[int] = mapped_column(Integer, nullable=False)
    step_id: Mapped[str] = mapped_column(String(64), nullable=False)
    cycle: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    outcome: Mapped[str] = mapped_column(String(16), nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(64))
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ToolReceipt(Base):
    """Idempotency receipt committed atomically with its sandbox business effect."""

    __tablename__ = "tool_receipts"
    __table_args__ = (
        CheckConstraint("octet_length(arguments_hash) = 32", name="ck_tool_receipts_hash_length"),
        UniqueConstraint(
            "run_id", "plan_version", "step_id", name="uq_tool_receipts_run_version_step"
        ),
        UniqueConstraint("idempotency_key", name="uq_tool_receipts_idempotency_key"),
        ForeignKeyConstraint(
            ["run_id", "plan_version"],
            ["run_plans.run_id", "run_plans.plan_version"],
            ondelete="RESTRICT",
        ),
        Index("ix_tool_receipts_run_committed", "run_id", "committed_at"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    plan_version: Mapped[int] = mapped_column(Integer, nullable=False)
    step_id: Mapped[str] = mapped_column(String(64), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(160), nullable=False)
    arguments_hash: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    record_table: Mapped[str] = mapped_column(String(32), nullable=False)
    record_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    effect_metadata: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    committed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AuditEvent(Base):
    """Sanitized append-oriented history for decisions and execution transitions."""

    __tablename__ = "audit_events"
    __table_args__ = (
        Index("ix_audit_events_run_created", "run_id", "created_at"),
        Index("ix_audit_events_actor_created", "actor_session_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("runs.id", ondelete="RESTRICT"), nullable=False
    )
    actor_session_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("sessions.id", ondelete="RESTRICT"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    metadata_json: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
