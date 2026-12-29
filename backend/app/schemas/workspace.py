"""Bounded workspace metadata and human-authored change contracts."""

from datetime import date
from typing import Annotated, Literal, cast
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    StringConstraints,
    field_validator,
    model_serializer,
)

from app.agent.state import AgentRunStatus

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]


class WorkspaceModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class PlanningResult(WorkspaceModel):
    run_id: UUID
    status: AgentRunStatus
    mode: Literal["live", "replay"] = "live"
    plan_version: int | None
    failure_code: str | None
    missing_fields: list[str]


class CustomerProfile(WorkspaceModel):
    industry: ShortText = ""
    requirements: Note = ""
    preferred_language: Literal["English", "Tamil", "Hindi"] = "English"
    notes: Note = ""


class TaskValues(WorkspaceModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
    description: Note = ""
    due_date: date | None = None
    status: Literal["TODO", "IN_PROGRESS", "DONE"] = "TODO"
    completion_note: Note = ""


class WorkspaceContext(WorkspaceModel):
    contract_version: Literal[2] = 2
    profile: CustomerProfile = Field(default_factory=CustomerProfile)
    tasks: list[TaskValues] = Field(default_factory=list, max_length=20)
    template_id: str | None = Field(default=None, max_length=64)
    template_version: int | None = Field(default=None, ge=1)
    template_instructions: Note = ""
    follow_up_run_id: UUID | None = None


class CustomerDetails(WorkspaceModel):
    company_name: str = Field(min_length=2, max_length=120)
    contact_name: str = Field(min_length=2, max_length=100)
    contact_email: str = Field(max_length=254)

    @field_validator("contact_email")
    @classmethod
    def synthetic_email(cls, value: str) -> str:
        from app.schemas.planning import normalize_email

        email = normalize_email(value)
        if not email.endswith(".test"):
            raise ValueError("Use a synthetic email ending in .test")
        return email

    @field_validator("company_name", "contact_name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return " ".join(value.split())


class CustomerCreate(CustomerDetails):
    submission_id: UUID
    profile: CustomerProfile = Field(default_factory=CustomerProfile)
    synthetic_confirmed: Literal[True]
    consent_confirmed: Literal[True]


class RevisionInput(WorkspaceModel):
    expected_revision: int = Field(ge=1)


class ChangeArguments(WorkspaceModel):
    @model_serializer(mode="wrap")
    def preserve_existing_plan_hashes(
        self, handler: SerializerFunctionWrapHandler
    ) -> dict[str, object]:
        result = cast(dict[str, object], handler(self))
        for key in ("details", "archive"):
            if result.get(key) is None:
                result.pop(key, None)
        return result


class ProfileChangeArguments(ChangeArguments):
    customer_id: UUID
    expected_revision: int = Field(ge=1)
    profile: CustomerProfile
    details: CustomerDetails | None = None
    archive: Literal[True] | None = None


class TaskChangeArguments(ChangeArguments):
    customer_id: UUID
    task_id: UUID | None = None
    expected_revision: int = Field(ge=0)
    task: TaskValues
    archive: Literal[True] | None = None


class TemplateInput(WorkspaceModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
    description: Note = ""
    instructions: Note = ""
    actions: list[Literal["create_customer", "upsert_crm", "draft_welcome_email"]] = Field(
        min_length=1, max_length=3
    )
    tasks: list[TaskValues] = Field(default_factory=list, max_length=20)
    expected_version: int = Field(default=0, ge=0)


class CsvInput(WorkspaceModel):
    filename: str = Field(max_length=120)
    content: str = Field(max_length=1_048_576)
    synthetic_confirmed: Literal[True]


class RowCorrection(WorkspaceModel):
    company_name: str = Field(max_length=120)
    contact_name: str = Field(max_length=100)
    contact_email: str = Field(max_length=254)
    industry: ShortText = ""
    requirements: Note = ""
    preferred_language: Literal["English", "Tamil", "Hindi"] = "English"
    notes: Note = ""
    template_id: str = Field(default="standard", max_length=64)
    excluded: bool = False
    expected_revision: int = Field(ge=1)


class RowPlanning(WorkspaceModel):
    synthetic_confirmed: Literal[True]
    consent_confirmed: Literal[True]
    retry_planning: bool = False


class CustomerView(WorkspaceModel):
    id: UUID
    company_name: str
    contact_name: str
    contact_email: str
    created_at: str
    revision: int
    profile: CustomerProfile
    open_tasks: int
    completed_tasks: int
    workflow_status: str
    partial_completion: bool
    archived: bool = False


class CustomerPage(WorkspaceModel):
    items: list[CustomerView]
    total: int
    limit: int
    offset: int


class TaskView(TaskValues):
    id: UUID
    revision: int
    overdue: bool
    archived: bool = False


class RunView(WorkspaceModel):
    run_id: UUID
    company_name: str
    requester: str
    status: str
    mode: str
    kind: str
    created_at: str
    plan_version: int | None
    failure_code: str | None


class RunPage(WorkspaceModel):
    items: list[RunView]
    total: int
    limit: int
    offset: int


class TemplateView(WorkspaceModel):
    id: str
    version: int
    definition: TemplateInput
    builtin: bool


class ImportRowView(WorkspaceModel):
    id: UUID
    row_number: int
    revision: int
    values: dict[str, object]
    errors: list[str]
    excluded: bool
    run_id: UUID | None
    run_status: str | None
    can_retry_planning: bool


class ImportView(WorkspaceModel):
    id: UUID
    filename: str
    created_at: str
    rows: list[ImportRowView]
