"""Retain deleted customers and tasks as archived audit records."""

import sqlalchemy as sa
from alembic import op

revision = "0007_customer_crud"
down_revision = "0006_customer_workspace"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("customers", "onboarding_tasks"):
        op.add_column(
            table, sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false())
        )


def downgrade() -> None:
    for table in ("onboarding_tasks", "customers"):
        op.drop_column(table, "archived")
