"""Fixture-ID-only deterministic provider for labelled synthetic replay."""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from app.llm.base import ProviderResult
from app.llm.errors import (
    ReplayFixtureError,
    ReplayFixtureMismatchError,
    ReplayFixtureNotFoundError,
)
from app.schemas.planning import NormalizedRequest, ProposedPlan

REPLAY_FIXTURE_IDS = frozenset({"acme_onboarding", "northstar_onboarding"})
PROMPT_VERSION = "planner_v1"


class RecordedFixture(BaseModel):
    """Strict fixture document containing its exact matching intake and output."""

    model_config = ConfigDict(extra="forbid")

    fixture_id: str
    mode: Literal["replay"]
    model: Literal["recorded-fixture"]
    prompt_version: Literal["planner_v1"]
    request: NormalizedRequest
    plan: ProposedPlan


class ReplayPlanner:
    """Return a recorded plan only when the explicit ID and full input match."""

    def request_for_fixture(self, *, fixture_id: str) -> NormalizedRequest:
        """Return the synthetic intake for a known fixture ID."""
        return self._load_fixture(fixture_id).request

    def plan(self, request: NormalizedRequest, *, fixture_id: str) -> ProviderResult:
        fixture = self._load_fixture(fixture_id)
        if fixture.request != request:
            raise ReplayFixtureMismatchError(
                "The selected replay fixture does not match this normalized request"
            )
        return ProviderResult(
            mode="replay",
            plan=fixture.plan,
            model=fixture.model,
            prompt_version=fixture.prompt_version,
            latency_ms=0,
            input_tokens=None,
            output_tokens=None,
            fixture_id=fixture.fixture_id,
        )

    @staticmethod
    def _load_fixture(fixture_id: str) -> RecordedFixture:
        """Load and validate only an allowlisted packaged fixture."""
        if fixture_id not in REPLAY_FIXTURE_IDS:
            raise ReplayFixtureNotFoundError("Choose a supported replay fixture ID")
        fixture_path = Path(__file__).resolve().parents[1] / "fixtures" / f"{fixture_id}.json"
        try:
            fixture = RecordedFixture.model_validate_json(fixture_path.read_text(encoding="utf-8"))
        except (OSError, ValidationError, ValueError) as error:
            raise ReplayFixtureError("The recorded replay fixture is invalid") from error
        if fixture.fixture_id != fixture_id:
            raise ReplayFixtureError("The recorded replay fixture ID is invalid")
        return fixture
