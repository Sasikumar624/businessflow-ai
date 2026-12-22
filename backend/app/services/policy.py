"""Deterministic request completeness and scoped duplicate policy."""

import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from app.llm.errors import PlannerSemanticError
from app.schemas.planning import ActionName, NormalizedRequest, OnboardingInput, ProposedPlan

DuplicateEmailLookup = Callable[[UUID, str], Awaitable[bool]]
_EMAIL_PATTERN = re.compile(
    r"[A-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?"
    r"(?:\.[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?)+",
    re.IGNORECASE,
)
_COMPANY_PATTERN = re.compile(
    r"\b(?:please\s+)?onboard\s+(?P<company>[A-Z0-9][A-Z0-9 &.'-]{0,118}?)"
    r"(?=\s*(?:[.!?]|\b(?:our\s+)?contact\b|$))",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class RequestAssessment:
    """A request either needs explicit clarification or is complete for planning."""

    status: Literal["NEEDS_INPUT", "READY"]
    normalized_request: NormalizedRequest | None
    missing_fields: tuple[str, ...]
    reason: Literal["missing_data", "duplicate_email", "unsupported_action_set"] | None = None


def parse_natural_language_request(
    request_text: str,
    *,
    consent_confirmed: bool,
    requested_actions: list[ActionName] | None = None,
) -> OnboardingInput:
    """Extract only explicit fields from the supported synthetic intake sentence shape."""
    if len(request_text) > 4000:
        raise ValueError("request_text exceeds the 4,000 character limit")
    bounded_text = request_text
    emails = _EMAIL_PATTERN.findall(bounded_text)
    email = emails[0].lower() if len(emails) == 1 else None
    contact_name: str | None = None
    if email is not None:
        contact_match = re.search(
            rf"\b(?:our\s+)?contact\s+is\s+(?P<name>[^,;.!?\n]+?)\s+at\s+{re.escape(emails[0])}",
            bounded_text,
            re.IGNORECASE,
        )
        if contact_match is not None:
            contact_name = contact_match.group("name").strip()

    company_match = _COMPANY_PATTERN.search(bounded_text)
    company_name = company_match.group("company").strip() if company_match else None
    payload: dict[str, object] = {
        "company_name": company_name,
        "contact_name": contact_name,
        "contact_email": email,
        "consent_confirmed": consent_confirmed,
        "request_text": bounded_text,
    }
    if requested_actions is not None:
        payload["requested_actions"] = requested_actions
    return OnboardingInput.model_validate(payload)


async def assess_onboarding_request(
    request: OnboardingInput,
    *,
    scope_id: UUID,
    duplicate_email_lookup: DuplicateEmailLookup,
) -> RequestAssessment:
    """Normalize complete intake and check duplicates within trusted server scope."""
    missing = tuple(
        field
        for field, value in (
            ("company_name", request.company_name),
            ("contact_name", request.contact_name),
            ("contact_email", request.contact_email),
            ("consent_confirmed", request.consent_confirmed),
        )
        if not value
    )
    if missing:
        return RequestAssessment("NEEDS_INPUT", None, missing, "missing_data")

    if "create_customer" not in request.requested_actions and {
        "upsert_crm",
        "draft_welcome_email",
    }.intersection(request.requested_actions):
        return RequestAssessment(
            "NEEDS_INPUT", None, ("requested_actions",), "unsupported_action_set"
        )

    assert request.company_name is not None
    assert request.contact_name is not None
    assert request.contact_email is not None
    if await duplicate_email_lookup(scope_id, str(request.contact_email)):
        return RequestAssessment("NEEDS_INPUT", None, ("contact_email",), "duplicate_email")

    normalized = NormalizedRequest(
        company_name=" ".join(request.company_name.split()),
        contact_name=" ".join(request.contact_name.split()),
        contact_email=str(request.contact_email).lower(),
        consent_confirmed=True,
        requested_actions=[action for action in request.requested_actions],
        request_text=request.request_text,
        workspace=request.workspace,
    )
    return RequestAssessment("READY", normalized, ())


def validate_plan_semantics(request: NormalizedRequest, plan: ProposedPlan) -> None:
    """Enforce exact requested actions, stable order, and intake-bound arguments."""
    from app.schemas.planning import CreateCustomerStep, DraftWelcomeEmailStep, UpsertCrmStep
    from app.schemas.workspace import ProfileChangeArguments

    if request.change is not None:
        expected = (
            "update_customer_profile"
            if isinstance(request.change, ProfileChangeArguments)
            else "apply_onboarding_task"
        )
        if (
            request.requested_actions != [expected]
            or len(plan.steps) != 1
            or plan.steps[0].tool != expected
            or plan.steps[0].arguments != request.change
        ):
            raise PlannerSemanticError("The change does not match the exact requested values")
        return

    action_order = ("create_customer", "upsert_crm", "draft_welcome_email")
    expected_ids = [action for action in action_order if action in request.requested_actions]
    if [step.step_id for step in plan.steps] != expected_ids:
        raise PlannerSemanticError("The plan actions or dependency order do not match the request")

    for step in plan.steps:
        if isinstance(step, CreateCustomerStep):
            arguments = step.arguments
            matches = (
                arguments.company_name == request.company_name
                and arguments.contact_name == request.contact_name
                and arguments.contact_email == request.contact_email
            )
        elif isinstance(step, (UpsertCrmStep, DraftWelcomeEmailStep)):
            matches = step.arguments.contact_email == request.contact_email
        else:
            matches = False
        if not matches:
            raise PlannerSemanticError("A plan argument conflicts with the normalized request")
