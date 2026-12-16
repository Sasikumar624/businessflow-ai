"""PostgreSQL checkpoint connection and stable run-thread helpers."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import cast
from uuid import UUID

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command
from sqlalchemy.engine import make_url

from app.agent.state import AgentState


def checkpoint_config(run_id: UUID) -> RunnableConfig:
    """Use the persisted run UUID as the stable LangGraph thread ID."""
    return {"configurable": {"thread_id": str(run_id)}}


async def invoke_checkpointed_graph(
    graph: CompiledStateGraph[AgentState, None, AgentState, AgentState],
    initial_state: AgentState,
) -> AgentState:
    """Invoke using the run UUID as thread ID after the caller authorizes its owner."""
    return cast(
        AgentState,
        await graph.ainvoke(
            initial_state,
            config=checkpoint_config(UUID(initial_state["run_id"])),
        ),
    )


async def resume_checkpointed_graph(
    graph: CompiledStateGraph[AgentState, None, AgentState, AgentState],
    *,
    run_id: UUID,
    approval_reference: dict[str, object],
) -> AgentState:
    """Resume a saved approval interrupt using a server-validated reference."""
    return cast(
        AgentState,
        await graph.ainvoke(
            Command(resume=approval_reference),
            config=checkpoint_config(run_id),
        ),
    )


def psycopg_connection_string(database_url: str) -> str:
    """Convert the validated SQLAlchemy URL while preserving query options such as SSL."""
    url = make_url(database_url)
    if url.drivername != "postgresql+psycopg":
        raise ValueError("Checkpoint storage requires a postgresql+psycopg URL")
    return url.set(drivername="postgresql").render_as_string(hide_password=False)


@asynccontextmanager
async def open_postgres_checkpointer(database_url: str) -> AsyncIterator[AsyncPostgresSaver]:
    """Open one async saver connection; the caller owns its bounded lifetime."""
    connection_string = psycopg_connection_string(database_url)
    async with AsyncPostgresSaver.from_conn_string(connection_string) as checkpointer:
        yield checkpointer
