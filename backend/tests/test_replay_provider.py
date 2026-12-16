"""Replay fixtures are deterministic, labelled, and require exact input matching."""

import pytest

from app.llm.errors import ReplayFixtureMismatchError, ReplayFixtureNotFoundError
from app.llm.replay import REPLAY_FIXTURE_IDS, ReplayPlanner
from app.schemas.planning import NormalizedRequest
from app.services.planning import plan_replay


def acme_request(**changes: object) -> NormalizedRequest:
    values: dict[str, object] = {
        "company_name": "Acme Ltd",
        "contact_name": "Priya Sharma",
        "contact_email": "priya@acme.test",
        "consent_confirmed": True,
        "requested_actions": ["create_customer", "upsert_crm", "draft_welcome_email"],
        "request_text": None,
    }
    values.update(changes)
    return NormalizedRequest.model_validate(values)


def test_replay_is_deterministic_and_explicitly_labelled() -> None:
    request = acme_request()

    first = plan_replay(request, fixture_id="acme_onboarding")
    second = plan_replay(request, fixture_id="acme_onboarding")

    assert first.mode == "replay"
    assert first.fixture_id == "acme_onboarding"
    assert first.model == "recorded-fixture"
    assert first.prompt_version == "planner_v1"
    assert first.latency_ms == 0
    assert first.input_tokens is None and first.output_tokens is None
    assert first.plan == second.plan


def test_unknown_fixture_ids_are_rejected_without_path_access() -> None:
    assert "acme_onboarding" in REPLAY_FIXTURE_IDS
    with pytest.raises(ReplayFixtureNotFoundError):
        ReplayPlanner().plan(acme_request(), fixture_id="..\\.env")


def test_replay_rejects_a_fixture_that_does_not_match_the_request() -> None:
    mismatched = acme_request(contact_name="Priya Changed")

    with pytest.raises(ReplayFixtureMismatchError):
        ReplayPlanner().plan(mismatched, fixture_id="acme_onboarding")


def test_northstar_fixture_is_a_distinct_synthetic_example() -> None:
    request = NormalizedRequest(
        company_name="Northstar Labs",
        contact_name="Dev Patel",
        contact_email="dev@northstar.test",
        consent_confirmed=True,
        requested_actions=["create_customer", "upsert_crm", "draft_welcome_email"],
    )

    result = ReplayPlanner().plan(request, fixture_id="northstar_onboarding")

    assert result.mode == "replay"
    assert result.plan.steps[0].arguments.company_name == "Northstar Labs"
