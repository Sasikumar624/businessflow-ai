"""Private MCP stdio server exposing only approved sandbox write tools."""

import asyncio
import logging
import os
import sys
from typing import Literal
from uuid import UUID

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.logging import configure_logging, emit_event
from app.db.session import database
from app.mcp_tools.contracts import ToolInvocation, ToolReceiptResult
from app.mcp_tools.execution import (
    ToolArguments,
    ToolExecutionDenied,
    ToolName,
    execute_approved_step,
)
from app.schemas.planning import (
    CreateCustomerArguments,
    DraftWelcomeEmailArguments,
    UpsertCrmArguments,
)
from app.schemas.workspace import (
    CustomerDetails,
    CustomerProfile,
    ProfileChangeArguments,
    TaskChangeArguments,
    TaskValues,
)

logger = logging.getLogger("app.mcp_tools.server")


def build_server(
    invocation: ToolInvocation,
    *,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
) -> MCPServer:
    """Build an invocation-bound server; trusted identifiers never enter tool schemas."""
    factory = session_factory or database.session_factory
    server = MCPServer(
        "businessflow-sandbox",
        instructions="Writes only synthetic sandbox records for an approved stored plan.",
    )

    async def invoke(tool: ToolName, arguments: ToolArguments) -> ToolReceiptResult:
        try:
            async with factory() as session, session.begin():
                result = await execute_approved_step(
                    session,
                    invocation=invocation,
                    tool=tool,
                    arguments=arguments,
                )
            emit_event(
                "mcp_step_committed",
                run_id=invocation.run_id,
                step_id=tool,
                plan_version=invocation.plan_version,
            )
            return result
        except ToolExecutionDenied as error:
            raise ToolError(error.code) from None
        except ValidationError:
            raise ToolError("invalid_arguments") from None
        except IntegrityError as error:
            diagnostic = getattr(error.orig, "diag", None)
            constraint_name = getattr(diagnostic, "constraint_name", None)
            if constraint_name == "uq_customers_scope_email":
                raise ToolError("duplicate_customer") from None
            raise ToolError("effect_conflict") from None
        except SQLAlchemyError as error:
            logger.warning("MCP database operation failed: %s", type(error).__name__)
            raise ToolError("tool_unavailable") from None
        except Exception as error:
            logger.warning("MCP tool failed: %s", type(error).__name__)
            raise ToolError("tool_failed") from None

    @server.tool()
    async def create_customer(
        company_name: str,
        contact_name: str,
        contact_email: str,
    ) -> ToolReceiptResult:
        """Create the approved synthetic customer in the caller's sandbox scope."""
        try:
            arguments = CreateCustomerArguments(
                company_name=company_name,
                contact_name=contact_name,
                contact_email=contact_email,
            )
        except ValidationError:
            raise ToolError("invalid_arguments") from None
        return await invoke("create_customer", arguments)

    @server.tool()
    async def upsert_crm(contact_email: str) -> ToolReceiptResult:
        """Upsert the approved customer into the local sandbox CRM table."""
        try:
            arguments = UpsertCrmArguments(contact_email=contact_email)
        except ValidationError:
            raise ToolError("invalid_arguments") from None
        return await invoke("upsert_crm", arguments)

    @server.tool()
    async def draft_welcome_email(
        contact_email: str,
        subject: str,
        body: str,
    ) -> ToolReceiptResult:
        """Save the approved welcome email content as a draft without sending it."""
        try:
            arguments = DraftWelcomeEmailArguments(
                contact_email=contact_email,
                subject=subject,
                body=body,
            )
        except ValidationError:
            raise ToolError("invalid_arguments") from None
        return await invoke("draft_welcome_email", arguments)

    @server.tool()
    async def update_customer_profile(
        customer_id: str,
        expected_revision: int,
        profile: CustomerProfile,
        details: CustomerDetails | None = None,
        archive: Literal[True] | None = None,
    ) -> ToolReceiptResult:
        """Apply only an exact independently approved profile revision."""
        return await invoke(
            "update_customer_profile",
            ProfileChangeArguments(
                customer_id=UUID(customer_id),
                expected_revision=expected_revision,
                profile=profile,
                details=details,
                archive=archive,
            ),
        )

    @server.tool()
    async def apply_onboarding_task(
        customer_id: str,
        expected_revision: int,
        task: TaskValues,
        task_id: str | None = None,
        archive: Literal[True] | None = None,
    ) -> ToolReceiptResult:
        """Apply only an exact independently approved task revision."""
        return await invoke(
            "apply_onboarding_task",
            TaskChangeArguments(
                customer_id=UUID(customer_id),
                expected_revision=expected_revision,
                task_id=UUID(task_id) if task_id else None,
                task=task,
                archive=archive,
            ),
        )

    return server


def _load_invocation() -> ToolInvocation:
    """Read and then discard the parent-only execution context from the environment."""
    raw_context = os.environ.pop("BUSINESSFLOW_MCP_INVOCATION", None)
    if raw_context is None:
        raise RuntimeError("MCP invocation context is unavailable")
    try:
        return ToolInvocation.model_validate_json(raw_context)
    except ValidationError:
        logger.error("MCP invocation context failed validation")
        raise RuntimeError("MCP invocation context is invalid") from None


def main() -> None:
    """Run stdio only; use Psycopg's required selector loop in the Windows child."""
    logging.basicConfig(stream=sys.stderr, level=logging.INFO)
    configure_logging()
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

    logger.info("MCP child process entered main")
    invocation = _load_invocation()
    emit_event("mcp_started", run_id=invocation.run_id, plan_version=invocation.plan_version)
    logger.info(
        "MCP invocation validated run_id=%s plan_version=%d",
        invocation.run_id,
        invocation.plan_version,
    )
    server = build_server(invocation)
    logger.info("MCP stdio server starting run_id=%s", invocation.run_id)
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
