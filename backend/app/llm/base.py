"""Typed provider boundary for proposed onboarding plans."""

from dataclasses import dataclass
from typing import Literal, Protocol

from app.schemas.planning import NormalizedRequest, ProposedPlan


@dataclass(frozen=True)
class ProviderResult:
    mode: Literal["live", "replay"]
    plan: ProposedPlan
    model: str
    prompt_version: str
    latency_ms: int
    input_tokens: int | None
    output_tokens: int | None
    fixture_id: str | None = None


class PlannerProvider(Protocol):
    async def plan(
        self, request: NormalizedRequest, *, repair_feedback: str | None = None
    ) -> ProviderResult:
        """Return an untrusted typed plan and sanitized provider metadata."""
