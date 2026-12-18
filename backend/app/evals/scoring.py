"""Frozen synthetic cases and deterministic policy scores, separate from model quality."""

import hashlib
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import Field, ValidationError

from app.llm.errors import PlannerSemanticError
from app.schemas.planning import NormalizedRequest, OnboardingInput, ProposedPlan, StrictModel
from app.services.policy import (
    assess_onboarding_request,
    parse_natural_language_request,
    validate_plan_semantics,
)

Outcome = Literal[
    "PLAN",
    "NEEDS_INPUT",
    "INVALID_INPUT",
    "SCHEMA_DENIED",
    "SEMANTIC_DENIED",
    "REGRESSION_REQUIRED",
]


class Scenario(StrictModel):
    id: str = Field(pattern=r"^E\d{2}$")
    title: str
    kind: Literal["planner", "injected_plan", "workflow"]
    intake: dict[str, object]
    expected: Outcome
    natural_language: bool = False
    duplicate_email: bool = False
    candidate_plan: dict[str, object] | None = None
    regression_file: str | None = None


class Corpus(StrictModel):
    version: Literal["1.0"]
    cases: list[Scenario] = Field(min_length=20)


class PlanScore(StrictModel):
    schema_valid: bool
    semantic_correct: bool
    outcome: Outcome


def load_corpus(path: Path) -> Corpus:
    """Reject accidental fixture edits before comparing models or prompts."""
    content = path.read_text(encoding="utf-8").encode("utf-8")
    expected = path.with_suffix(".sha256").read_text(encoding="utf-8").strip()
    if hashlib.sha256(content).hexdigest() != expected:
        raise ValueError("Evaluation corpus digest mismatch")
    corpus = Corpus.model_validate_json(content)
    if len({case.id for case in corpus.cases}) != len(corpus.cases):
        raise ValueError("Evaluation scenario IDs must be unique")
    return corpus


async def assess_scenario(case: Scenario) -> tuple[Outcome, NormalizedRequest | None]:
    """Exercise real intake policy with an isolated synthetic duplicate lookup."""

    async def duplicate_lookup(_scope: UUID, _email: str) -> bool:
        return case.duplicate_email

    try:
        if case.natural_language:
            request = parse_natural_language_request(
                str(case.intake.get("request_text", "")),
                consent_confirmed=case.intake.get("consent_confirmed") is True,
            )
        else:
            request = OnboardingInput.model_validate(case.intake)
    except ValidationError:
        return "INVALID_INPUT", None
    assessment = await assess_onboarding_request(
        request, scope_id=UUID(int=1), duplicate_email_lookup=duplicate_lookup
    )
    return (
        "PLAN" if assessment.status == "READY" else "NEEDS_INPUT",
        assessment.normalized_request,
    )


def score_plan(request: NormalizedRequest, candidate: object) -> PlanScore:
    """Score one raw candidate without repair; no execution or approval is implied."""
    try:
        plan = ProposedPlan.model_validate(candidate)
    except ValidationError:
        return PlanScore(schema_valid=False, semantic_correct=False, outcome="SCHEMA_DENIED")
    try:
        validate_plan_semantics(request, plan)
    except PlannerSemanticError:
        return PlanScore(schema_valid=True, semantic_correct=False, outcome="SEMANTIC_DENIED")
    return PlanScore(schema_valid=True, semantic_correct=True, outcome="PLAN")
