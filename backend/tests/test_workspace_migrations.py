"""Run the frozen migration chain in disposable schemas of the isolated test DB."""

import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import MetaData, Table, create_engine, insert, select
from sqlalchemy.engine import make_url
from sqlalchemy.schema import CreateSchema, DropSchema

from tests.conftest import test_database_url


@pytest.mark.parametrize("legacy", [False, True])
def test_workspace_migration_preserves_legacy_rows_and_repeats_safely(legacy: bool) -> None:
    schema = "workspace_migration_" + uuid4().hex
    engine = create_engine(test_database_url)
    migration_url = (
        make_url(test_database_url)
        .update_query_dict({"options": f"-csearch_path={schema}"})
        .render_as_string(hide_password=False)
    )
    temporary_engine = create_engine(migration_url)
    customer_id, scope_id = uuid4(), uuid4()

    def migrate(revision: str) -> None:
        result = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", revision],
            cwd=Path(__file__).resolve().parents[1],
            capture_output=True,
            timeout=60,
            env={
                **os.environ,
                "TEST_DATABASE_URL": migration_url,
                "DATABASE_TARGET": "test",
                "APP_ENV": "test",
                "LLM_MODE": "replay",
                "LLM_LIVE_ENABLED": "false",
                "GROQ_API_KEY": "",
            },
        )
        assert result.returncode == 0, "Disposable schema migration failed; no credentials logged."

    try:
        with engine.begin() as connection:
            connection.execute(CreateSchema(schema))
        if legacy:
            migrate("0005_execution_audit")
            with temporary_engine.begin() as connection:
                customers = Table("customers", MetaData(), autoload_with=connection)
                connection.execute(
                    insert(customers).values(
                        id=customer_id,
                        scope_id=scope_id,
                        company_name="Legacy Synthetic",
                        contact_name="Demo Contact",
                        contact_email="legacy@example.test",
                    )
                )
        migrate("head")
        migrate("head")
        with temporary_engine.connect() as connection:
            customers = Table("customers", MetaData(), autoload_with=connection)
            assert "profile" in customers.c and "revision" in customers.c
            assert "archived" in customers.c
            if legacy:
                row = (
                    connection.execute(select(customers).where(customers.c.id == customer_id))
                    .mappings()
                    .one()
                )
                assert row["scope_id"] == scope_id and row["company_name"] == "Legacy Synthetic"
                assert row["profile"] == {} and row["revision"] == 1
                assert row["archived"] is False
            for name in (
                "onboarding_tasks",
                "onboarding_templates",
                "customer_imports",
                "customer_import_rows",
            ):
                assert Table(name, MetaData(), autoload_with=connection).name == name
    finally:
        temporary_engine.dispose()
        with engine.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))
        engine.dispose()
