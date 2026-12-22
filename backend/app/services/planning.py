"""Authorized live planning orchestration with quota and sanitized usage records."""

import asyncio
import time
from datetime import UTC, datetime
from typing import Protocol, cast
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.logging import emit_event
from app.db.models import LlmUsage, UserSession
from app.llm.base import PlannerProvider, ProviderResult
from app.llm.errors import (
    PlannerBusyError,
    PlannerDisabledError,
    PlannerError,
    PlannerOutputError,
    PlannerSemanticError,
)
from app.llm.groq import MODEL_ID, PROMPT_VERSION, GroqPlanner, workspace_token_reservation
from app.llm.replay import ReplayPlanner
from app.schemas.planning import NormalizedRequest
from app.services.llm_quota import reserve_live_attempt
from app.services.policy import validate_plan_semantics


class ClosableGroqClient(Protocol):
    async def close(self) -> None: ...


REQUEST_TIMEOUT_SECONDS = 30
_LIVE_REQUEST_SLOT = asyncio.Semaphore(1)


def plan_replay(request: NormalizedRequest, *, fixture_id: str) -> ProviderResult:
    """Return an explicitly selected matching fixture, labelled as replay."""
    result = ReplayPlanner().plan(request, fixture_id=fixture_id)
    validate_plan_semantics(request, result.plan)
    return result


async def plan_live(
    request: NormalizedRequest,
    *,
    session_id: UUID,
    db: AsyncSession,
    provider: PlannerProvider | None = None,
) -> ProviderResult:
    """Run one authorized live planning attempt; never returns a replay substitute."""
    settings = get_settings()
    owner = await db.scalar(
        select(UserSession).where(
            UserSession.id == session_id,
            UserSession.role.in_(("operator", "approver")),
            UserSession.mode == "live",
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > datetime.now(UTC),
        )
    )
    if owner is None or not settings.llm_live_enabled or settings.llm_mode != "live":
        raise PlannerDisabledError("Live planning is unavailable for this session")
    if settings.groq_api_key is None:
        raise PlannerDisabledError("The live planner is not configured")

    if _LIVE_REQUEST_SLOT.locked():
        raise PlannerBusyError("A live planning request is already in progress")
    await _LIVE_REQUEST_SLOT.acquire()
    try:
        return await _run_reserved_live_plan(
            request,
            session_id=session_id,
            db=db,
            settings=settings,
            provider=provider,
        )
    finally:
        _LIVE_REQUEST_SLOT.release()


async def _run_reserved_live_plan(
    request: NormalizedRequest,
    *,
    session_id: UUID,
    db: AsyncSession,
    settings: Settings,
    provider: PlannerProvider | None,
) -> ProviderResult:
    """Reserve per attempt, allow one output repair, and persist sanitized usage."""
    if settings.groq_api_key is None:
        raise PlannerDisabledError("The live planner is not configured")
    selected_provider = provider
    client: ClosableGroqClient | None = None
    if selected_provider is None:
        from importlib import import_module

        groq_module = import_module("groq")
        client_factory = groq_module.AsyncGroq
        client = cast(
            ClosableGroqClient,
            client_factory(
                api_key=settings.groq_api_key.get_secret_value(),
                timeout=REQUEST_TIMEOUT_SECONDS,
                max_retries=0,
            ),
        )
        selected_provider = GroqPlanner(client)

    try:
        repair_feedback: str | None = None
        for attempt in range(2):
            await db.commit()
            await reserve_live_attempt(
                db, session_id=session_id, reserved_tokens=workspace_token_reservation(request)
            )
            started = time.perf_counter()
            try:
                result = await selected_provider.plan(request, repair_feedback=repair_feedback)
                if result.mode != "live":
                    raise PlannerOutputError("The live provider returned an incorrect mode")
                validate_plan_semantics(request, result.plan)
            except (PlannerOutputError, PlannerSemanticError) as error:
                await _record_usage(
                    db,
                    session_id=session_id,
                    latency_ms=int((time.perf_counter() - started) * 1000),
                    status="FAILED",
                    error_code=error.code,
                )
                if attempt == 0:
                    repair_feedback = error.code
                    continue
                raise
            except PlannerError as error:
                await _record_usage(
                    db,
                    session_id=session_id,
                    latency_ms=int((time.perf_counter() - started) * 1000),
                    status="FAILED",
                    error_code=error.code,
                )
                raise
            except Exception as error:
                await _record_usage(
                    db,
                    session_id=session_id,
                    latency_ms=int((time.perf_counter() - started) * 1000),
                    status="FAILED",
                    error_code="planner_unexpected_error",
                )
                raise PlannerError("The live planner failed") from error

            await _record_usage(
                db,
                session_id=session_id,
                latency_ms=result.latency_ms,
                status="SUCCEEDED",
                input_tokens=result.input_tokens,
                output_tokens=result.output_tokens,
            )
            return result
    finally:
        if client is not None:
            await client.close()
    raise PlannerError("The live planner exhausted its bounded repair attempt")


async def _record_usage(
    db: AsyncSession,
    *,
    session_id: UUID,
    latency_ms: int,
    status: str,
    error_code: str | None = None,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
) -> None:
    """Persist only mode/model/prompt, bounded usage and stable error metadata."""
    db.add(
        LlmUsage(
            session_id=session_id,
            mode="live",
            model=MODEL_ID,
            prompt_version=PROMPT_VERSION,
            latency_ms=max(0, latency_ms),
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            status=status,
            error_code=error_code,
        )
    )
    await db.commit()
    emit_event(
        "planner_attempt",
        mode="live",
        model=MODEL_ID,
        prompt_version=PROMPT_VERSION,
        latency_ms=latency_ms,
        status=status,
        error_code=error_code,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
    )
