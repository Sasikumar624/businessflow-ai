"""Application persistence models for session-scoped Day 1 runs."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    String,
    func,
)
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
