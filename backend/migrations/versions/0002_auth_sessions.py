"""Add private users and explicit demo/private session identities."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_auth_sessions"
down_revision: str | None = "0001_initial_sessions_runs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("username", sa.String(length=64), nullable=False),
        sa.Column("password_hash", sa.String(length=512), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("role IN ('operator', 'approver')", name="ck_users_role"),
        sa.CheckConstraint(
            "username = lower(btrim(username))", name="ck_users_username_normalized"
        ),
        sa.CheckConstraint("length(password_hash) > 0", name="ck_users_password_hash_nonempty"),
    )
    op.create_index("ix_users_username", "users", ["username"], unique=True)

    op.add_column("sessions", sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column(
        "sessions",
        sa.Column("role", sa.String(length=16), nullable=False, server_default="demo"),
    )
    op.create_foreign_key(
        "fk_sessions_user_id_users", "sessions", "users", ["user_id"], ["id"], ondelete="RESTRICT"
    )
    op.create_check_constraint(
        "ck_sessions_identity_mode",
        "sessions",
        "(role = 'demo' AND user_id IS NULL AND mode = 'replay') OR "
        "(role IN ('operator', 'approver') AND user_id IS NOT NULL)",
    )
    op.create_check_constraint(
        "ck_sessions_role", "sessions", "role IN ('operator', 'approver', 'demo')"
    )
    op.create_index("ix_sessions_user_id", "sessions", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_sessions_user_id", table_name="sessions")
    op.drop_constraint("ck_sessions_identity_mode", "sessions", type_="check")
    op.drop_constraint("fk_sessions_user_id_users", "sessions", type_="foreignkey")
    op.drop_column("sessions", "role")
    op.drop_column("sessions", "user_id")
    op.drop_index("ix_users_username", table_name="users")
    op.drop_table("users")
