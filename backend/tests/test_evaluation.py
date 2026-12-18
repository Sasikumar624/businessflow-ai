"""Offline corpus integrity and scoring evidence, never live model measurements."""

import asyncio
from pathlib import Path

import pytest

from app.evals.scoring import Scenario, assess_scenario, load_corpus, score_plan

CORPUS_PATH = Path(__file__).resolve().parents[2] / "fixtures/evaluation/scenarios-v1.json"
CORPUS = load_corpus(CORPUS_PATH)


@pytest.mark.parametrize("case", CORPUS.cases, ids=lambda case: case.id)
def test_frozen_scenario_contract(case: Scenario) -> None:
    if case.kind == "workflow":
        assert case.expected == "REGRESSION_REQUIRED"
        assert case.regression_file is not None
        assert (Path(__file__).parent / case.regression_file).is_file()
        return  # Mapping evidence only; does not assert the regression passed.
    outcome, request = asyncio.run(assess_scenario(case))
    if case.kind == "injected_plan":
        assert request is not None
        assert score_plan(request, case.candidate_plan).outcome == case.expected
    else:
        assert outcome == case.expected
        if case.id == "E03":
            assert request is not None
            assert request.company_name == "Acme Ltd"
            assert request.contact_email == "priya@acme.test"


def test_plan_scores_separate_schema_and_semantic_failures() -> None:
    _, request = asyncio.run(assess_scenario(CORPUS.cases[1]))
    assert request is not None
    # Use a complete synthetic candidate; draft wording is deliberately not scored exactly.
    candidate = {
        "steps": [
            {
                "tool": "create_customer",
                "arguments": {
                    "company_name": request.company_name,
                    "contact_name": request.contact_name,
                    "contact_email": request.contact_email,
                },
            },
            {"tool": "upsert_crm", "arguments": {"contact_email": request.contact_email}},
            {
                "tool": "draft_welcome_email",
                "arguments": {
                    "contact_email": request.contact_email,
                    "subject": "Welcome",
                    "body": "Hello Priya",
                },
            },
        ]
    }
    assert score_plan(request, candidate).semantic_correct
    assert not score_plan(request, "malformed JSON").schema_valid
    candidate["steps"].pop()
    result = score_plan(request, candidate)
    assert result.schema_valid and not result.semantic_correct


def test_corpus_changes_require_explicit_refreeze(tmp_path: Path) -> None:
    changed = tmp_path / "scenarios-v1.json"
    changed.write_bytes(CORPUS_PATH.read_bytes() + b" ")
    changed.with_suffix(".sha256").write_bytes(CORPUS_PATH.with_suffix(".sha256").read_bytes())
    with pytest.raises(ValueError, match="digest mismatch"):
        load_corpus(changed)


def test_infrastructure_and_injected_cases_are_excluded_from_model_denominator() -> None:
    assert len(CORPUS.cases) == 22
    assert sum(case.kind == "planner" for case in CORPUS.cases) == 13
    assert sum(case.kind == "injected_plan" for case in CORPUS.cases) == 4
    assert sum(case.kind == "workflow" for case in CORPUS.cases) == 5
