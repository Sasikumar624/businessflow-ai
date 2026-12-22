"""Strict, model-independent contracts for onboarding requests and proposed plans."""

import re
from typing import Annotated, Literal, cast

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    StringConstraints,
    field_validator,
    model_serializer,
)

from app.schemas.workspace import ProfileChangeArguments, TaskChangeArguments, WorkspaceContext

CompanyName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
ContactName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
RequestText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)]


def normalize_email(value: str) -> str:
    """Apply a conservative ASCII email check and canonical lowercase form."""
    normalized = value.strip().lower()
    if len(normalized) > 254 or not re.fullmatch(
        r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+",
        normalized,
    ):
        raise ValueError("contact_email must be a valid email address")
    return normalized


Email = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=3, max_length=254),
    AfterValidator(normalize_email),
]
ActionName = Literal["create_customer", "upsert_crm", "draft_welcome_email"]


def default_requested_actions() -> list[ActionName]:
    """Return the bounded standard onboarding action set."""
    return ["create_customer", "upsert_crm", "draft_welcome_email"]


class StrictModel(BaseModel):
    """Base contract that rejects undeclared provider or client fields."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class OnboardingInput(StrictModel):
    """Bounded intake; consent is supplied explicitly by the form, never inferred."""

    company_name: CompanyName | None = None
    contact_name: ContactName | None = None
    contact_email: Email | None = None
    consent_confirmed: bool = False
    requested_actions: list[ActionName] = Field(
        default_factory=default_requested_actions,
        min_length=1,
        max_length=3,
    )
    request_text: RequestText | None = None
    workspace: WorkspaceContext | None = None

    @field_validator("requested_actions")
    @classmethod
    def reject_duplicate_actions(cls, value: list[ActionName]) -> list[ActionName]:
        if len(value) != len(set(value)):
            raise ValueError("requested_actions cannot contain duplicates")
        return value


class NormalizedRequest(StrictModel):
    """Complete canonical request used as the input to deterministic policy."""

    company_name: CompanyName
    contact_name: ContactName
    contact_email: Email
    consent_confirmed: Literal[True]
    requested_actions: list[
        ActionName | Literal["update_customer_profile", "apply_onboarding_task"]
    ] = Field(min_length=1, max_length=3)
    request_text: RequestText | None = None
    workspace: WorkspaceContext | None = None
    change: ProfileChangeArguments | TaskChangeArguments | None = None

    @model_serializer(mode="wrap")
    def legacy_compatible_dump(self, handler: SerializerFunctionWrapHandler) -> dict[str, object]:
        result = cast(dict[str, object], handler(self))
        if self.workspace is None:
            result.pop("workspace", None)
        if self.change is None:
            result.pop("change", None)
        return result


class CreateCustomerArguments(StrictModel):
    company_name: CompanyName
    contact_name: ContactName
    contact_email: Email


class UpsertCrmArguments(StrictModel):
    contact_email: Email


class DraftWelcomeEmailArguments(StrictModel):
    contact_email: Email
    subject: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class CreateCustomerStep(StrictModel):
    step_id: Literal["create_customer"] = "create_customer"
    tool: Literal["create_customer"]
    arguments: CreateCustomerArguments


class UpsertCrmStep(StrictModel):
    step_id: Literal["upsert_crm"] = "upsert_crm"
    tool: Literal["upsert_crm"]
    arguments: UpsertCrmArguments


class DraftWelcomeEmailStep(StrictModel):
    step_id: Literal["draft_welcome_email"] = "draft_welcome_email"
    tool: Literal["draft_welcome_email"]
    arguments: DraftWelcomeEmailArguments


class ProfileChangeStep(StrictModel):
    step_id: Literal["update_customer_profile"] = "update_customer_profile"
    tool: Literal["update_customer_profile"]
    arguments: ProfileChangeArguments


class TaskChangeStep(StrictModel):
    step_id: Literal["apply_onboarding_task"] = "apply_onboarding_task"
    tool: Literal["apply_onboarding_task"]
    arguments: TaskChangeArguments


PlanStep = Annotated[
    CreateCustomerStep | UpsertCrmStep | DraftWelcomeEmailStep | ProfileChangeStep | TaskChangeStep,
    Field(discriminator="tool"),
]


class ProposedPlan(StrictModel):
    """Untrusted proposed actions; policy validation is still required before use."""

    steps: list[PlanStep] = Field(min_length=1, max_length=3)

    @field_validator("steps")
    @classmethod
    def reject_duplicate_steps(cls, value: list[PlanStep]) -> list[PlanStep]:
        ids = [step.step_id for step in value]
        if len(ids) != len(set(ids)):
            raise ValueError("plan step IDs must be unique")
        return value
