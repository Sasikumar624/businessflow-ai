"""Workspace queries and configuration. Business writes remain in approved MCP effects."""

import csv
import io
from datetime import UTC, datetime
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy import Select, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.db.models import Customer, Run, ToolReceipt, User, UserSession
from app.db.workspace_models import (
    CustomerImport,
    CustomerImportRow,
    OnboardingTask,
    OnboardingTemplate,
)
from app.schemas.planning import OnboardingInput
from app.schemas.workspace import (
    CustomerProfile,
    CustomerView,
    ImportRowView,
    ImportView,
    TaskValues,
    TaskView,
    TemplateInput,
    TemplateView,
    WorkspaceContext,
)

BUILTINS = {
    "standard": TemplateInput(
        name="Standard onboarding",
        description="Customer, sandbox CRM and welcome draft",
        actions=["create_customer", "upsert_crm", "draft_welcome_email"],
        tasks=[TaskValues(title="Review onboarding requirements")],
    ),
    "customer-only": TemplateInput(
        name="Customer record only",
        description="Create only the customer record",
        actions=["create_customer"],
    ),
    "customer-crm": TemplateInput(
        name="Customer and CRM",
        description="Create customer and sandbox CRM",
        actions=["create_customer", "upsert_crm"],
    ),
}


def visible_scopes(actor: UserSession) -> Select[UUID]:
    """Private scope membership is derived from immutable session attribution."""
    query = select(UserSession.scope_id)
    if actor.role == "approver":
        return query.where(UserSession.role == "operator", UserSession.user_id.is_not(None))
    if actor.role == "operator":
        return query.where(UserSession.role == "operator", UserSession.user_id == actor.user_id)
    return query.where(UserSession.id == actor.id)


async def customer_for_actor(db: AsyncSession, actor: UserSession, customer_id: UUID) -> Customer:
    customer = await db.scalar(
        select(Customer).where(
            Customer.id == customer_id, Customer.scope_id.in_(visible_scopes(actor))
        )
    )
    if customer is None:
        raise ApiError(404, "customer_unavailable", "Customer unavailable.")
    return customer


async def customer_view(db: AsyncSession, customer: Customer) -> CustomerView:
    tasks = list(
        await db.scalars(
            select(OnboardingTask).where(
                OnboardingTask.customer_id == customer.id, OnboardingTask.archived.is_(False)
            )
        )
    )
    run = await db.scalar(
        select(Run)
        .join(ToolReceipt, ToolReceipt.run_id == Run.id)
        .where(ToolReceipt.record_id == customer.id, ToolReceipt.step_id == "create_customer")
        .order_by(Run.created_at.desc())
        .limit(1)
    )
    return CustomerView(
        id=customer.id,
        company_name=customer.company_name,
        contact_name=customer.contact_name,
        contact_email=customer.contact_email,
        created_at=customer.created_at.isoformat(),
        profile=CustomerProfile.model_validate(customer.profile),
        revision=customer.revision,
        archived=customer.archived,
        open_tasks=sum(t.status != "DONE" for t in tasks),
        completed_tasks=sum(t.status == "DONE" for t in tasks),
        workflow_status=run.status if run else "LEGACY",
        partial_completion=run is not None and run.status != "COMPLETED",
    )


def task_view(task: OnboardingTask) -> TaskView:
    return TaskView(
        id=task.id,
        revision=task.revision,
        archived=task.archived,
        overdue=task.due_date is not None
        and task.due_date < datetime.now(UTC).date()
        and task.status != "DONE",
        **{key: getattr(task, key) for key in TaskValues.model_fields},
    )


async def templates(db: AsyncSession, actor: UserSession) -> list[TemplateView]:
    result = [
        TemplateView(id=key, version=1, definition=value, builtin=True)
        for key, value in BUILTINS.items()
    ]
    if actor.role == "demo":
        return result
    rows = list(
        await db.scalars(
            select(OnboardingTemplate)
            .where(OnboardingTemplate.owner_user_id == actor.user_id)
            .order_by(OnboardingTemplate.version.desc())
            .limit(200)
        )
    )
    seen: set[UUID] = set()
    for row in rows:
        if row.family_id not in seen:
            seen.add(row.family_id)
            result.append(
                TemplateView(
                    id=str(row.family_id),
                    version=row.version,
                    definition=TemplateInput.model_validate(row.definition),
                    builtin=False,
                )
            )
    return result


async def template_context(
    db: AsyncSession, actor: UserSession, template_id: str, profile: CustomerProfile
) -> tuple[TemplateInput, WorkspaceContext]:
    selected = next((t for t in await templates(db, actor) if t.id == template_id), None)
    if selected is None:
        raise ApiError(404, "template_unavailable", "Select an available template.")
    return selected.definition, WorkspaceContext(
        profile=profile,
        tasks=selected.definition.tasks,
        template_id=selected.id,
        template_version=selected.version,
        template_instructions=selected.definition.instructions,
    )


async def save_template(
    db: AsyncSession, actor: UserSession, payload: TemplateInput, family_id: UUID | None
) -> TemplateView:
    if (
        len(set(payload.actions)) != len(payload.actions)
        or "create_customer" not in payload.actions
    ):
        raise ApiError(
            422, "template_actions_invalid", "Select unique actions including customer creation."
        )
    await db.scalar(
        select(User.id)
        .where(User.id == actor.user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    current = (
        await db.scalar(
            select(func.max(OnboardingTemplate.version)).where(
                OnboardingTemplate.family_id == family_id,
                OnboardingTemplate.owner_user_id == actor.user_id,
            )
        )
        if family_id
        else 0
    )
    if (family_id and current is None) or (current or 0) != payload.expected_version:
        raise ApiError(
            409, "template_version_conflict", "Reload the current template before saving."
        )
    count = await db.scalar(
        select(func.count())
        .select_from(OnboardingTemplate)
        .where(OnboardingTemplate.owner_user_id == actor.user_id)
    )
    if count and count >= 200:
        raise ApiError(429, "template_limit", "Template version storage limit reached.")
    row = OnboardingTemplate(
        owner_user_id=actor.user_id,
        family_id=family_id or uuid4(),
        name=payload.name,
        version=(current or 0) + 1,
        definition=payload.model_dump(mode="json"),
    )
    db.add(row)
    try:
        await db.commit()
    except IntegrityError as error:
        await db.rollback()
        raise ApiError(
            409, "template_conflict", "A template with that name/version already exists."
        ) from error
    return TemplateView(
        id=str(row.family_id), version=row.version, definition=payload, builtin=False
    )


async def accessible_import(
    db: AsyncSession, actor: UserSession, import_id: UUID
) -> CustomerImport:
    row = await db.scalar(
        select(CustomerImport).where(
            CustomerImport.id == import_id, CustomerImport.owner_user_id == actor.user_id
        )
    )
    if row is None:
        raise ApiError(404, "import_unavailable", "Import unavailable.")
    return row


async def validate_import_row(
    db: AsyncSession, actor: UserSession, values: dict[str, object], repeated: bool
) -> list[str]:
    errors: list[str] = []
    try:
        request = OnboardingInput.model_validate(
            {k: values.get(k) for k in ("company_name", "contact_name", "contact_email")}
        )
        if not request.company_name or not request.contact_name or not request.contact_email:
            errors.append("Company, contact and email are required.")
        elif not request.contact_email.endswith(".test"):
            errors.append("Use a fictional email ending in .test.")
        else:
            existing = await db.scalar(
                select(Customer.id)
                .where(
                    Customer.scope_id.in_(visible_scopes(actor)),
                    Customer.contact_email == request.contact_email,
                )
                .limit(1)
            )
            if existing:
                errors.append(
                    "An existing customer matches this email. Review Customers before proceeding."
                )
        CustomerProfile.model_validate(
            {
                k: values.get(k, "English" if k == "preferred_language" else "")
                for k in CustomerProfile.model_fields
            }
        )
        await template_context(
            db, actor, str(values.get("template_id", "standard")), CustomerProfile()
        )
    except ValidationError as error:
        field = (
            str(error.errors()[0]["loc"][0])
            if error.errors() and error.errors()[0]["loc"]
            else "customer fields"
        )
        errors.append(f"Check {field.replace('_', ' ')}: value is missing or invalid.")
    except ApiError as error:
        errors.append(error.message)
    except ValueError:
        errors.append("Invalid customer fields or profile.")
    if repeated:
        errors.append("This email occurs more than once in the included CSV rows.")
    return errors


async def import_view(db: AsyncSession, actor: UserSession, batch: CustomerImport) -> ImportView:
    rows = list(
        await db.scalars(
            select(CustomerImportRow)
            .where(CustomerImportRow.import_id == batch.id)
            .order_by(CustomerImportRow.row_number)
        )
    )
    emails = [
        str(row.values.get("contact_email", "")).strip().lower() for row in rows if not row.excluded
    ]
    result = []
    for row in rows:
        email = str(row.values.get("contact_email", "")).strip().lower()
        run = await db.get(Run, row.run_id) if row.run_id else None
        errors = (
            await validate_import_row(db, actor, row.values, emails.count(email) > 1)
            if not row.run_id
            else []
        )
        result.append(
            ImportRowView(
                id=row.id,
                row_number=row.row_number,
                revision=row.revision,
                values=row.values,
                errors=errors,
                excluded=row.excluded,
                run_id=row.run_id,
                run_status=run.status if run else None,
                can_retry_planning=run is not None
                and (
                    run.status == "QUEUED"
                    or (
                        run.status == "FAILED"
                        and run.failure_stage in {"prepare", "plan", "validate"}
                    )
                ),
            )
        )
    return ImportView(
        id=batch.id, filename=batch.filename, created_at=batch.created_at.isoformat(), rows=result
    )


def parse_csv(content: str) -> list[dict[str, object]]:
    if len(content.encode("utf-8")) > 1_048_576 or "\x00" in content:
        raise ApiError(
            422, "csv_size_invalid", "CSV must be UTF-8 text without null bytes and at most 1 MiB."
        )
    required = {"company_name", "contact_name", "contact_email"}
    allowed = required | set(CustomerProfile.model_fields) | {"template_id"}
    try:
        reader = csv.DictReader(io.StringIO(content.lstrip("\ufeff")), strict=True)
        headers = reader.fieldnames or []
        if (
            len(set(headers)) != len(headers)
            or not required.issubset(headers)
            or not set(headers).issubset(allowed)
        ):
            raise ApiError(
                422,
                "csv_headers_invalid",
                "Use unique supported headers including company_name, contact_name and contact_email.",
            )
        rows: list[dict[str, object]] = []
        for raw in reader:
            if None in raw or any(v is None for v in raw.values()):
                raise ApiError(422, "csv_row_invalid", "A row has a different number of columns.")
            row: dict[str, object] = {k: str(v).strip() for k, v in raw.items()}
            row["contact_email"] = str(row.get("contact_email", "")).lower()
            for field in ("company_name", "contact_name"):
                row[field] = " ".join(str(row.get(field, "")).split())
            row["template_id"] = row.get("template_id") or "standard"
            row["preferred_language"] = row.get("preferred_language") or "English"
            rows.append(row)
            if len(rows) > 50:
                raise ApiError(422, "csv_row_limit", "CSV supports at most 50 data rows.")
        if not rows:
            raise ApiError(422, "csv_empty", "CSV must contain at least one customer.")
        return rows
    except csv.Error as error:
        raise ApiError(422, "csv_invalid", "CSV format is invalid.") from error
