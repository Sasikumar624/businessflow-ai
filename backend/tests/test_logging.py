"""Structured telemetry excludes payloads and isolates concurrent request context."""

import asyncio
import io
import json
import logging
from collections.abc import Iterator
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from starlette.types import Message, Receive, Scope, Send

from app.core.logging import (
    JsonFormatter,
    RequestLoggingMiddleware,
    emit_event,
    request_id_context,
)


@pytest.fixture
def events() -> Iterator[io.StringIO]:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("app.events")
    previous_level = logger.level
    logger.setLevel(logging.INFO)
    logger.addHandler(handler)
    try:
        yield stream
    finally:
        logger.removeHandler(handler)
        logger.setLevel(previous_level)


def test_events_drop_payloads_and_do_not_format_exceptions(events: io.StringIO) -> None:
    run_id = uuid4()
    emit_event(
        "step_started",
        run_id=run_id,
        step_id="create_customer",
        arguments={"email": "private@example.test"},
        claim_token="secret-token",
        database_url="postgresql://secret",
        error_code="bad\nprivate@example.test",
    )
    logging.getLogger("app.events").error("secret %s", "private@example.test", exc_info=True)
    rows = [json.loads(line) for line in events.getvalue().splitlines()]
    assert rows[0]["run_id"] == str(run_id)
    assert rows[0]["step_id"] == "create_customer"
    assert rows[1]["event"] == "application_diagnostic"
    assert not any(value in events.getvalue() for value in ("private", "secret", "postgresql"))


@pytest.mark.parametrize(
    "step",
    [
        "create_customer",
        "upsert_crm",
        "draft_welcome_email",
        "update_customer_profile",
        "apply_onboarding_task",
        "arbitrary_sql",
    ],
)
def test_workspace_step_telemetry_is_bounded(step: str, events: io.StringIO) -> None:
    run_id = uuid4()
    emit_event("step_finished", run_id=run_id, step_id=step, notes="private notes")
    row = json.loads(events.getvalue())
    assert row["run_id"] == str(run_id)
    assert row.get("step_id") == (None if step == "arbitrary_sql" else step)
    assert "private" not in events.getvalue() and "notes" not in row


def test_http_generates_new_ids_and_omits_paths_headers_and_queries(
    client: TestClient,
    events: io.StringIO,
) -> None:
    first = client.get("/health?email=private@example.test", headers={"X-Request-ID": "secret"})
    second = client.get("/health")
    assert first.status_code == second.status_code == 200
    assert UUID(first.headers["x-request-id"]) != UUID(second.headers["x-request-id"])
    rows = [json.loads(line) for line in events.getvalue().splitlines()]
    assert rows[0]["request_id"] == first.headers["x-request-id"]
    assert rows[0]["status_code"] == 200
    assert "private" not in events.getvalue() and "secret" not in events.getvalue()


def test_concurrent_requests_correlate_run_and_reset_context(events: io.StringIO) -> None:
    ids = [uuid4(), uuid4()]

    async def endpoint(scope: Scope, receive: Receive, send: Send) -> None:
        scope["path_params"] = {"run_id": scope["run"]}
        await asyncio.sleep(0)
        emit_event("planner_result", run_id=scope["run"], mode="replay")
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    async def exercise() -> None:
        async def receive() -> Message:
            return {"type": "http.request", "body": b""}

        async def send(message: Message) -> None:
            pass

        middleware = RequestLoggingMiddleware(endpoint)
        await asyncio.gather(
            *(middleware({"type": "http", "run": str(run)}, receive, send) for run in ids)
        )
        assert request_id_context.get() is None

    asyncio.run(exercise())
    rows = [json.loads(line) for line in events.getvalue().splitlines()]
    pairs = {(row["run_id"], row["request_id"]) for row in rows}
    assert len(pairs) == 2
    assert len({row["request_id"] for row in rows}) == 2


def test_exception_logs_safe_failure_and_resets_context(events: io.StringIO) -> None:
    async def endpoint(scope: Scope, receive: Receive, send: Send) -> None:
        raise RuntimeError("private@example.test")

    async def exercise() -> None:
        async def receive() -> Message:
            return {"type": "http.request"}

        async def send(message: Message) -> None:
            pass

        with pytest.raises(RuntimeError):
            await RequestLoggingMiddleware(endpoint)({"type": "http"}, receive, send)
        assert request_id_context.get() is None

    asyncio.run(exercise())
    row = json.loads(events.getvalue())
    assert row["event"] == "http_failed" and row["status_code"] == 500
    assert "private" not in events.getvalue()
