"""Add approved profiles/tasks and bounded workspace configuration."""

import sqlalchemy as sa
from alembic import op

revision = "0006_customer_workspace"
down_revision = "0005_execution_audit"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("customers", sa.Column("profile", sa.JSON(), nullable=False, server_default="{}"))
    op.add_column(
        "customers", sa.Column("revision", sa.Integer(), nullable=False, server_default="1")
    )
    op.add_column("approvals", sa.Column("reason", sa.String(1000), nullable=True))
    op.create_table(
        "onboarding_tasks",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("customer_id", sa.UUID(), sa.ForeignKey("customers.id"), nullable=False),
        sa.Column("scope_id", sa.UUID(), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("completion_note", sa.Text(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.CheckConstraint("revision >= 1", name="ck_onboarding_task_revision"),
        sa.CheckConstraint(
            "status IN ('TODO','IN_PROGRESS','DONE')", name="ck_onboarding_task_status"
        ),
    )
    op.create_index("ix_onboarding_tasks_customer_id", "onboarding_tasks", ["customer_id"])
    op.create_index("ix_onboarding_tasks_scope_id", "onboarding_tasks", ["scope_id"])
    op.create_table(
        "onboarding_templates",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("owner_user_id", sa.UUID(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("family_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("definition", sa.JSON(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("owner_user_id", "name", "version"),
    )
    op.create_index(
        "ix_onboarding_templates_owner_user_id", "onboarding_templates", ["owner_user_id"]
    )
    op.create_index("ix_onboarding_templates_family_id", "onboarding_templates", ["family_id"])
    op.create_table(
        "customer_imports",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("owner_user_id", sa.UUID(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("filename", sa.String(120), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_customer_imports_owner_user_id", "customer_imports", ["owner_user_id"])
    op.create_table(
        "customer_import_rows",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("import_id", sa.UUID(), sa.ForeignKey("customer_imports.id"), nullable=False),
        sa.Column("row_number", sa.Integer(), nullable=False),
        sa.Column("values", sa.JSON(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("excluded", sa.Boolean(), nullable=False),
        sa.Column("run_id", sa.UUID(), sa.ForeignKey("runs.id"), nullable=True, unique=True),
        sa.UniqueConstraint("import_id", "row_number"),
    )
    op.create_index("ix_customer_import_rows_import_id", "customer_import_rows", ["import_id"])


def downgrade() -> None:
    for table in (
        "customer_import_rows",
        "customer_imports",
        "onboarding_templates",
        "onboarding_tasks",
    ):
        op.drop_table(table)
    op.drop_column("approvals", "reason")
    op.drop_column("customers", "revision")
    op.drop_column("customers", "profile")
