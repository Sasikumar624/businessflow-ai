"""Context-managed MCP stdio client with a subprocess-capable event loop."""

import asyncio
import logging
import sys
import threading
from collections.abc import Coroutine
from concurrent.futures import Future
from pathlib import Path
from typing import Any, cast

from mcp import Client, StdioServerParameters
from mcp.types import TextContent
from pydantic import ValidationError

from app.core.logging import emit_event
from app.mcp_tools.contracts import ToolInvocation, ToolReceiptResult

logger = logging.getLogger(__name__)
ALLOWED_TOOLS = frozenset(
    {
        "create_customer",
        "upsert_crm",
        "draft_welcome_email",
        "update_customer_profile",
        "apply_onboarding_task",
    }
)
SAFE_TOOL_ERRORS = frozenset(
    {
        "invalid_arguments",
        "execution_not_authorized",
        "plan_arguments_mismatch",
        "idempotency_conflict",
        "receipt_target_missing",
        "step_dependency_missing",
        "duplicate_customer",
        "effect_conflict",
        "tool_unavailable",
    }
)
BACKEND_ROOT = Path(__file__).resolve().parents[2]
MCP_TRANSPORT_STARTUP_TIMEOUT_SECONDS = 45
MCP_WORKER_READY_TIMEOUT_SECONDS = 50
MCP_LIST_TOOLS_TIMEOUT_SECONDS = 15


class McpTransportError(Exception):
    """A local MCP stdio server could not be opened or completed a request."""


class McpToolCallError(Exception):
    """A tool returned a stable safe denial or failed to return a valid receipt."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class McpToolClient:
    """Own one stdio server subprocess for the lifetime of an async context."""

    def __init__(self, *, database_url: str, invocation: ToolInvocation) -> None:
        if not database_url:
            raise ValueError("A configured sandbox database is required")
        self._run_id = invocation.run_id
        self._plan_version = invocation.plan_version
        context_json = invocation.model_dump_json()
        parameters = StdioServerParameters(
            command=sys.executable,
            args=["-m", "app.mcp_tools.server"],
            cwd=BACKEND_ROOT,
            env={
                "DATABASE_URL": database_url,
                "BUSINESSFLOW_MCP_INVOCATION": context_json,
            },
        )
        self._parameters = parameters
        self._thread = threading.Thread(
            target=self._thread_main,
            name="businessflow-mcp",
            daemon=True,
        )
        self._ready = threading.Event()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._client: Client | None = None
        self._client_task: asyncio.Task[None] | None = None
        self._stop_event: asyncio.Event | None = None
        self._startup_failed = False
        self._startup_phase = "worker_start"
        self._entered = False

    async def __aenter__(self) -> "McpToolClient":
        """Start the server process and open the official MCP client session."""
        await asyncio.to_thread(self._thread.start)
        ready = await asyncio.to_thread(self._ready.wait, MCP_WORKER_READY_TIMEOUT_SECONDS)
        if not ready:
            logger.warning(
                "MCP startup timed out run_id=%s plan_version=%d phase=worker_ready",
                self._run_id,
                self._plan_version,
            )
            await self._stop_thread()
            raise McpTransportError("The private MCP server could not start")
        if self._startup_failed:
            await self._stop_thread()
            raise McpTransportError("The private MCP server could not start")
        self._entered = True
        return self

    async def __aexit__(self, exc_type: object, exc: object, traceback: object) -> None:
        """Close the MCP client, which shuts down and reaps its stdio child."""
        del exc_type, exc, traceback
        if self._entered:
            await self._stop_thread()
            self._entered = False

    async def list_tools(self) -> tuple[str, ...]:
        """Return registered tool names and fail closed if the server surface drifts."""
        client = self._require_client()
        try:
            result = await self._submit(client.list_tools())
        except Exception as error:
            logger.warning("MCP list_tools failed: %s", type(error).__name__)
            raise McpTransportError("The MCP tool list is unavailable") from None
        names = tuple(tool.name for tool in result.tools)
        if frozenset(names) != ALLOWED_TOOLS or len(names) != len(ALLOWED_TOOLS):
            raise McpTransportError("The MCP server exposed an unexpected tool set")
        return names

    async def call_tool(self, name: str, arguments: dict[str, object]) -> ToolReceiptResult:
        """Call one allowlisted tool and validate its structured receipt response."""
        if name not in ALLOWED_TOOLS:
            raise ValueError("The requested MCP tool is not allowlisted")
        client = self._require_client()
        try:
            result = await self._submit(client.call_tool(name, arguments, read_timeout_seconds=30))
        except Exception as error:
            logger.warning("MCP tool call failed: %s", type(error).__name__)
            raise McpTransportError("The MCP tool call did not complete") from None
        if result.is_error:
            message = next(
                (item.text for item in result.content if isinstance(item, TextContent)),
                "tool_failed",
            )
            code = next(
                (
                    candidate
                    for candidate in SAFE_TOOL_ERRORS
                    if message == candidate or message.endswith(f": {candidate}")
                ),
                "tool_failed",
            )
            raise McpToolCallError(code)
        try:
            return ToolReceiptResult.model_validate(result.structured_content)
        except ValidationError:
            raise McpTransportError("The MCP server returned an invalid receipt") from None

    def _thread_main(self) -> None:
        """Run client IO away from Uvicorn's Windows Psycopg selector loop."""
        loop = _new_mcp_event_loop()
        self._loop = loop
        asyncio.set_event_loop(loop)
        self._stop_event = asyncio.Event()
        self._client_task = loop.create_task(self._client_lifecycle())
        loop.run_forever()
        if not self._client_task.done():
            loop.run_until_complete(self._stop_client_task())
        loop.run_until_complete(loop.shutdown_asyncgens())
        loop.close()

    async def _client_lifecycle(self) -> None:
        """Own MCP context entry, request lifetime, and exit in one asyncio task."""
        client = Client(self._parameters)
        entered = False
        try:
            self._startup_phase = "transport_open_and_protocol_handshake"
            async with asyncio.timeout(MCP_TRANSPORT_STARTUP_TIMEOUT_SECONDS):
                await client.__aenter__()
            entered = True
            self._client = client
            self._startup_phase = "list_tools"
            async with asyncio.timeout(MCP_LIST_TOOLS_TIMEOUT_SECONDS):
                listing = await client.list_tools()
            self._startup_phase = "validate_tool_allowlist"
            names = tuple(tool.name for tool in listing.tools)
            if frozenset(names) != ALLOWED_TOOLS or len(names) != len(ALLOWED_TOOLS):
                raise McpTransportError("The MCP server exposed an unexpected tool set")
            self._startup_phase = "connected"
            self._ready.set()
            if self._stop_event is not None:
                await self._stop_event.wait()
        except Exception as error:
            failure_stage = "startup" if not self._ready.is_set() else "connected"
            emit_event(
                "mcp_transport_failed",
                run_id=self._run_id,
                plan_version=self._plan_version,
                phase=self._startup_phase,
                status=failure_stage,
                error_type=type(error).__name__,
            )
            self._startup_failed = failure_stage == "startup"
            logger.warning(
                "MCP worker failed stage=%s run_id=%s plan_version=%d phase=%s error_type=%s",
                failure_stage,
                self._run_id,
                self._plan_version,
                self._startup_phase,
                type(error).__name__,
            )
        finally:
            if entered:
                try:
                    await client.__aexit__(None, None, None)
                except Exception as error:
                    logger.warning(
                        "MCP shutdown failed run_id=%s plan_version=%d error_type=%s",
                        self._run_id,
                        self._plan_version,
                        type(error).__name__,
                    )
            self._client = None
            self._ready.set()

    async def _stop_client_task(self) -> None:
        """Request shutdown and await context cleanup on its owning task."""
        if self._stop_event is not None:
            self._stop_event.set()
        if self._client_task is not None:
            await self._client_task

    async def _stop_thread(self) -> None:
        """Ask the worker loop to close its client and wait for process cleanup."""
        loop = self._loop
        if loop is not None and loop.is_running():
            close_future = asyncio.run_coroutine_threadsafe(self._stop_client_task(), loop)
            await asyncio.wrap_future(close_future)
            loop.call_soon_threadsafe(loop.stop)
        await asyncio.to_thread(self._thread.join, 10)
        if self._thread.is_alive():
            logger.warning("MCP client worker did not stop within its cleanup budget")

    async def _submit(self, coroutine: Coroutine[Any, Any, Any]) -> Any:
        """Run one coroutine on the dedicated client loop and await it from the API loop."""
        loop = self._loop
        if loop is None or not loop.is_running():
            coroutine.close()
            raise McpTransportError("The MCP client is not running")
        future: Future[Any] = asyncio.run_coroutine_threadsafe(coroutine, loop)
        return await asyncio.wrap_future(future)

    def _require_client(self) -> Client:
        """Return the live client after context entry."""
        if not self._entered or self._client is None:
            raise McpTransportError("The MCP client is outside its context")
        return self._client


def _new_mcp_event_loop() -> asyncio.AbstractEventLoop:
    """Create a subprocess-capable loop on Windows and the default loop elsewhere."""
    if sys.platform == "win32":
        proactor_factory = getattr(asyncio, "ProactorEventLoop", None)
        if proactor_factory is None:
            raise RuntimeError("Windows Proactor event loop is unavailable")
        return cast(asyncio.AbstractEventLoop, proactor_factory())
    return asyncio.new_event_loop()
