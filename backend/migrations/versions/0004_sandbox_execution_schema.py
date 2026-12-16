"""Add immutable plan, approval, execution, and sandbox business tables."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_sandbox_execution_schema"
down_revision: str | None = "0003_llm_quota_usage"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "run_plans",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("plan_version", sa.Integer(), nullable=False),
        sa.Column("normalized_request", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("plan_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("plan_hash", sa.LargeBinary(length=32), nullable=False),
        sa.Column("mode", sa.String(length=16), nullable=False),
        sa.Column("model", sa.String(length=128), nullable=True),
        sa.Column("prompt_version", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("plan_version > 0", name="ck_run_plans_version_positive"),
        sa.CheckConstraint("octet_length(plan_hash) = 32", name="ck_run_plans_hash_length"),
        sa.ForeignKeyConstraint(["run_id"], ["runs.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", "plan_version", name="uq_run_plans_run_version"),
    )
    op.create_table(
        "customers",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scope_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("company_name", sa.String(length=120), nullable=False),
        sa.Column("contact_name", sa.String(length=100), nullable=False),
        sa.Column("contact_email", sa.String(length=254), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "contact_email = lower(btrim(contact_email))", name="ck_customers_email"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("scope_id", "contact_email", name="uq_customers_scope_email"),
    )
    op.create_index("ix_customers_scope_created", "customers", ["scope_id", "created_at"])
    op.create_table(
        "approvals",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("plan_version", sa.Integer(), nullable=False),
        sa.Column("plan_hash", sa.LargeBinary(length=32), nullable=False),
        sa.Column("decision", sa.String(length=16), nullable=False),
        sa.Column("actor_session_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("simulated", sa.Boolean(), nullable=False),
        sa.Column(
            "decided_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("decision IN ('APPROVED', 'REJECTED')", name="ck_approvals_decision"),
        sa.CheckConstraint("octet_length(plan_hash) = 32", name="ck_approvals_hash_length"),
        sa.ForeignKeyConstraint(["actor_session_id"], ["sessions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["run_id", "plan_version"],
            ["run_plans.run_id", "run_plans.plan_version"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", "plan_version", name="uq_approvals_run_version"),
    )
    op.create_table(
        "execution_claims",
        sa.Column("run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("owner_token_hash", sa.LargeBinary(length=32), nullable=False),
        sa.Column("fencing_counter", sa.Integer(), nullable=False),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("fencing_counter > 0", name="ck_execution_claims_fence_positive"),
        sa.CheckConstraint(
            "octet_length(owner_token_hash) = 32", name="ck_execution_claims_token_hash_length"
        ),
        sa.ForeignKeyConstraint(["run_id"], ["runs.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("run_id"),
    )
    op.create_table(
        "crm_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scope_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("fields", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("status IN ('ONBOARDED')", name="ck_crm_records_status"),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("scope_id", "customer_id", name="uq_crm_records_scope_customer"),
    )
    op.create_index("ix_crm_records_scope_updated", "crm_records", ["scope_id", "updated_at"])
    op.create_table(
        "email_outbox",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scope_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("plan_version", sa.Integer(), nullable=False),
        sa.Column("step_id", sa.String(length=64), nullable=False),
        sa.Column("recipient", sa.String(length=254), nullable=False),
        sa.Column("subject", sa.String(length=160), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("status = 'DRAFT'", name="ck_email_outbox_draft_only"),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["run_id", "plan_version"],
            ["run_plans.run_id", "run_plans.plan_version"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "run_id", "plan_version", "step_id", name="uq_email_outbox_run_version_step"
        ),
    )
    op.create_index("ix_email_outbox_scope_created", "email_outbox", ["scope_id", "created_at"])
    op.create_table(
        "step_attempts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("plan_version", sa.Integer(), nullable=False),
        sa.Column("step_id", sa.String(length=64), nullable=False),
        sa.Column("cycle", sa.Integer(), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("outcome", sa.String(length=16), nullable=False),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column(
            "started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("cycle >= 1", name="ck_step_attempts_cycle_positive"),
        sa.CheckConstraint(
            "attempt_number BETWEEN 1 AND 3", name="ck_step_attempts_number_bounded"
        ),
        sa.CheckConstraint(
            "outcome IN ('STARTED', 'SUCCEEDED', 'FAILED', 'TIMED_OUT')",
            name="ck_step_attempts_outcome",
        ),
        sa.ForeignKeyConstraint(
            ["run_id", "plan_version"],
            ["run_plans.run_id", "run_plans.plan_version"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "run_id",
            "plan_version",
            "step_id",
            "cycle",
            "attempt_number",
            name="uq_step_attempts_run_step_cycle_number",
        ),
    )
    op.create_index("ix_step_attempts_run_started", "step_attempts", ["run_id", "started_at"])
    op.create_table(
        "tool_receipts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("plan_version", sa.Integer(), nullable=False),
        sa.Column("step_id", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=160), nullable=False),
        sa.Column("arguments_hash", sa.LargeBinary(length=32), nullable=False),
        sa.Column("record_table", sa.String(length=32), nullable=False),
        sa.Column("record_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("effect_metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "committed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "octet_length(arguments_hash) = 32", name="ck_tool_receipts_hash_length"
        ),
        sa.ForeignKeyConstraint(
            ["run_id", "plan_version"],
            ["run_plans.run_id", "run_plans.plan_version"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "run_id", "plan_version", "step_id", name="uq_tool_receipts_run_version_step"
        ),
        sa.UniqueConstraint("idempotency_key", name="uq_tool_receipts_idempotency_key"),
    )
    op.create_index("ix_tool_receipts_run_committed", "tool_receipts", ["run_id", "committed_at"])


def downgrade() -> None:
    op.drop_index("ix_tool_receipts_run_committed", table_name="tool_receipts")
    op.drop_table("tool_receipts")
    op.drop_index("ix_step_attempts_run_started", table_name="step_attempts")
    op.drop_table("step_attempts")
    op.drop_index("ix_email_outbox_scope_created", table_name="email_outbox")
    op.drop_table("email_outbox")
    op.drop_index("ix_crm_records_scope_updated", table_name="crm_records")
    op.drop_table("crm_records")
    op.drop_table("execution_claims")
    op.drop_table("approvals")
    op.drop_index("ix_customers_scope_created", table_name="customers")
    op.drop_table("customers")
    op.drop_table("run_plans")
