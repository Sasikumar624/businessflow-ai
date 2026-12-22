"""Alembic environment using the application PostgreSQL URL."""

from collections.abc import MutableMapping
from logging.config import fileConfig
from typing import Literal

from alembic import context
from sqlalchemy import engine_from_config, pool, text

from app.core.config import get_settings
from app.db import (
    models,  # noqa: F401 - register metadata tables
    workspace_models,  # noqa: F401
)
from app.db.base import Base

settings = get_settings()
config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

try:
    database_url = settings.migration_url()
except ValueError as error:
    raise RuntimeError(str(error)) from error
config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
target_metadata = Base.metadata
hosted_migration = settings.database_target == "hosted"
CHECKPOINTER_TABLES = {
    "checkpoint_blobs",
    "checkpoint_migrations",
    "checkpoint_writes",
    "checkpoints",
}


def include_name(
    name: str | None,
    type_: Literal[
        "schema",
        "table",
        "column",
        "index",
        "unique_constraint",
        "foreign_key_constraint",
        "check_constraint",
    ],
    parent_names: MutableMapping[
        Literal["schema_name", "table_name", "schema_qualified_table_name"], str | None
    ],
) -> bool:
    """Keep LangGraph-owned checkpoint tables out of application migration diffs."""
    return not (type_ == "table" and name in CHECKPOINTER_TABLES)


def run_migrations_offline() -> None:
    """Render migrations without opening a database connection."""
    context.configure(
        url=database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        include_name=include_name,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations using a short-lived synchronous psycopg connection."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            include_name=include_name,
        )
        with context.begin_transaction():
            if hosted_migration:
                connection.execute(text("SELECT pg_advisory_xact_lock(1397119554)"))
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
