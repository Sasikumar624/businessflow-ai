"""PostgreSQL integration checks for the sandbox execution schema."""

from uuid import uuid4

import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from app.db.models import Customer
from app.db.session import database
from tests.conftest import run_db


def test_execution_migration_created_expected_tables() -> None:
    """The applied Alembic schema contains all tables required by Day 4."""

    async def read_tables() -> set[str]:
        async with database.session_factory() as session:
            connection = await session.connection()
            return await connection.run_sync(lambda sync: set(inspect(sync).get_table_names()))

    tables = run_db(read_tables())
    assert {
        "run_plans",
        "approvals",
        "execution_claims",
        "customers",
        "crm_records",
        "email_outbox",
        "step_attempts",
        "tool_receipts",
        "audit_events",
    } <= tables


def test_customer_email_is_unique_within_scope() -> None:
    """PostgreSQL prevents concurrent duplicate onboarding in the same scope."""
    scope_id = uuid4()
    customer_id = uuid4()

    async def exercise_constraint() -> None:
        async with database.session_factory() as session:
            session.add(
                Customer(
                    id=customer_id,
                    scope_id=scope_id,
                    company_name="Synthetic Example Ltd",
                    contact_name="Taylor Example",
                    contact_email="taylor@example.test",
                )
            )
            await session.commit()

        with pytest.raises(IntegrityError):
            async with database.session_factory() as session:
                session.add(
                    Customer(
                        scope_id=scope_id,
                        company_name="Another Synthetic Ltd",
                        contact_name="Taylor Example",
                        contact_email="taylor@example.test",
                    )
                )
                await session.commit()

        async with database.session_factory() as session:
            persisted = await session.get(Customer, customer_id)
            assert persisted is not None
            await session.delete(persisted)
            await session.commit()

    run_db(exercise_constraint())
