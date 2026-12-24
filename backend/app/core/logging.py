"""Local JSON telemetry with explicit safe fields; no payload or exception rendering."""

import json
import logging
import re
import sys
import time
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

from starlette.types import ASGIApp, Message, Receive, Scope, Send

request_id_context: ContextVar[str | None] = ContextVar("request_id", default=None)
Event = Literal[
    "http_completed",
    "http_failed",
    "planner_result",
    "planner_failed",
    "planner_attempt",
    "execution_claimed",
    "step_started",
    "step_finished",
    "receipt_reused",
    "execution_failed",
    "mcp_started",
    "mcp_transport_failed",
    "mcp_step_committed",
    "verification_finished",
]
_FIELDS = frozenset(
    {
        "request_id",
        "run_id",
        "step_id",
        "mode",
        "model",
        "prompt_version",
        "status",
        "latency_ms",
        "input_tokens",
        "output_tokens",
        "attempt_number",
        "cycle",
        "plan_version",
        "error_code",
        "status_code",
        "phase",
        "error_type",
    }
)
_STEPS = frozenset(
    {
        "create_customer",
        "upsert_crm",
        "draft_welcome_email",
        "update_customer_profile",
        "apply_onboarding_task",
    }
)


class JsonFormatter(logging.Formatter):
    """Ignore raw messages, args and exception text, even on legacy diagnostics."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "event": getattr(record, "event_name", "application_diagnostic"),
            "source": record.name,
        }
        values = getattr(record, "event_fields", {})
        if isinstance(values, dict):
            payload.update({key: value for key, value in values.items() if key in _FIELDS})
        return json.dumps(payload, separators=(",", ":"))


class JsonStreamHandler(logging.StreamHandler):
    businessflow_json = True


def configure_logging() -> None:
    """Configure stderr telemetry and suppress Uvicorn's raw URL access logs."""
    logging.getLogger("uvicorn.access").disabled = True
    # Uvicorn's outer error handler must not re-render an exception payload/traceback.
    for name in ("uvicorn", "uvicorn.error"):
        for handler in logging.getLogger(name).handlers:
            handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("app")
    if not any(getattr(handler, "businessflow_json", False) for handler in logger.handlers):
        handler = JsonStreamHandler(sys.__stderr__ or sys.stderr)
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


def emit_event(event: Event, **fields: object) -> None:
    """Drop unknown fields and unsafe values before logging server-owned metadata."""
    safe: dict[str, object] = {}
    fields["request_id"] = request_id_context.get()
    for key, value in fields.items():
        if key not in _FIELDS or value is None:
            continue
        if key in {"run_id", "request_id"}:
            try:
                safe[key] = str(UUID(str(value)))
            except ValueError:
                continue
        elif key == "step_id":
            if isinstance(value, str) and value in _STEPS:
                safe[key] = value
        elif isinstance(value, int) and not isinstance(value, bool):
            safe[key] = max(0, value)
        elif isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_./-]{1,64}", value):
            safe[key] = value
    logging.getLogger("app.events").info("", extra={"event_name": event, "event_fields": safe})


class RequestLoggingMiddleware:
    """Generate an untrusted-header-independent request ID and reset context reliably."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = str(uuid4())
        token = request_id_context.set(request_id)
        started = time.perf_counter()
        status_code = 500

        async def send_response(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                message["headers"] = [
                    *message.get("headers", []),
                    (b"x-request-id", request_id.encode("ascii")),
                ]
            await send(message)

        event: Event = "http_completed"
        try:
            await self.app(scope, receive, send_response)
        except BaseException:
            event = "http_failed"
            raise
        finally:
            emit_event(
                event,
                run_id=scope.get("path_params", {}).get("run_id"),
                status_code=status_code,
                latency_ms=int((time.perf_counter() - started) * 1000),
            )
            request_id_context.reset(token)
