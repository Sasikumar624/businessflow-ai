"""HTTP contracts and authentication for the customer workspace."""

from datetime import date
from typing import Annotated, Literal, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.state import AgentRunStatus
from app.api.dependencies import AuthContext, get_auth_context, require_csrf
from app.core.errors import ApiError
from app.db.session import get_db_session
from app.schemas.workspace import (
    CsvInput,
    CustomerCreate,
    CustomerPage,
    CustomerView,
    ImportView,
    PlanningResult,
    ProfileChangeArguments,
    RevisionInput,
    RowCorrection,
    RowPlanning,
    RunPage,
    TaskChangeArguments,
    TaskView,
    TemplateInput,
    TemplateView,
)
from app.schemas.workspace_intake import ClarificationView, IntakeCorrection, WorkspaceIntake
from app.services import workspace_operations as operations
from app.services import workspace_queries as queries
from app.services.clarification import correct_intake, saved_clarification
from app.services.intake_submissions import submission_run

router = APIRouter(prefix="/api/v1/workspace", tags=["workspace"])
Db = Annotated[AsyncSession, Depends(get_db_session)]
Auth = Annotated[AuthContext, Depends(get_auth_context)]
Limit = Annotated[int, Query(ge=1, le=50)]
Offset = Annotated[int, Query(ge=0, le=10000)]


def operator(auth: AuthContext, request: Request) -> None:
    require_csrf(request, auth)
    if auth.role != "operator" or auth.user is None:
        raise ApiError(403, "operator_required", "A private operator account is required.")


@router.get("/customers", response_model=CustomerPage)
async def customers(
    auth: Auth,
    db: Db,
    q: Annotated[str, Query(max_length=120)] = "",
    progress: Literal["all", "open_tasks", "overdue_tasks", "completed", "partial"] = "all",
    sort: Literal["newest", "oldest", "company", "activity"] = "newest",
    start: date | None = None,
    end: date | None = None,
    limit: Limit = 25,
    offset: Offset = 0,
    archived: bool = False,
) -> CustomerPage:
    return await queries.customers(
        actor=auth.session,
        db=db,
        q=q,
        progress=progress,
        sort=sort,
        start=start,
        end=end,
        limit=limit,
        offset=offset,
        archived=archived,
    )


@router.post("/customers", response_model=PlanningResult, status_code=201)
async def create_customer(
    payload: CustomerCreate, request: Request, auth: Auth, db: Db
) -> PlanningResult:
    operator(auth, request)
    return await operations.create_customer_proposal(payload=payload, actor=auth.session, db=db)


@router.get("/customers/{customer_id}", response_model=CustomerView)
async def customer_detail(customer_id: UUID, auth: Auth, db: Db) -> CustomerView:
    return await queries.customer_detail(customer_id=customer_id, actor=auth.session, db=db)


@router.get("/customers/{customer_id}/tasks", response_model=list[TaskView])
async def customer_tasks(customer_id: UUID, auth: Auth, db: Db) -> list[TaskView]:
    return await queries.customer_tasks(customer_id=customer_id, actor=auth.session, db=db)


@router.get("/customers/{customer_id}/drafts")
async def customer_drafts(customer_id: UUID, auth: Auth, db: Db) -> list[dict[str, object]]:
    return await queries.customer_drafts(customer_id=customer_id, actor=auth.session, db=db)


@router.get("/requests", response_model=RunPage)
async def requests(
    auth: Auth,
    db: Db,
    status: Annotated[
        str | None,
        Query(
            pattern="^(QUEUED|PLANNING|NEEDS_INPUT|WAITING_APPROVAL|EXECUTING|COMPLETED|REJECTED|FAILED)$"
        ),
    ] = None,
    mode: Literal["live", "replay"] | None = None,
    kind: Literal["all", "onboarding", "customer_change"] = "all",
    start: date | None = None,
    end: date | None = None,
    customer_id: UUID | None = None,
    limit: Limit = 25,
    offset: Offset = 0,
) -> RunPage:
    return await queries.requests(
        actor=auth.session,
        db=db,
        status=status,
        mode=mode,
        kind=kind,
        start=start,
        end=end,
        customer_id=customer_id,
        limit=limit,
        offset=offset,
    )


@router.get("/duplicates", response_model=CustomerPage)
async def duplicates(
    auth: Auth, db: Db, email: Annotated[str, Query(max_length=254)]
) -> CustomerPage:
    return await queries.duplicates(actor=auth.session, db=db, email=email)


@router.get("/templates", response_model=list[TemplateView])
async def list_templates(auth: Auth, db: Db) -> list[TemplateView]:
    return await operations.list_templates(actor=auth.session, db=db)


@router.post("/templates", response_model=TemplateView)
async def create_template(
    payload: TemplateInput, request: Request, auth: Auth, db: Db
) -> TemplateView:
    operator(auth, request)
    return await operations.create_template(payload=payload, actor=auth.session, db=db)


@router.post("/templates/{template_id}/versions", response_model=TemplateView)
async def version_template(
    template_id: UUID, payload: TemplateInput, request: Request, auth: Auth, db: Db
) -> TemplateView:
    operator(auth, request)
    return await operations.version_template(
        template_id=template_id, payload=payload, actor=auth.session, db=db
    )


@router.post("/intake", response_model=PlanningResult)
async def intake(payload: WorkspaceIntake, request: Request, auth: Auth, db: Db) -> PlanningResult:
    operator(auth, request)
    return await operations.intake(payload=payload, actor=auth.session, db=db)


@router.get("/intake-submissions/{submission_id}", response_model=PlanningResult)
async def intake_submission(submission_id: UUID, auth: Auth, db: Db) -> PlanningResult:
    run = await submission_run(db, auth.session, submission_id)
    return PlanningResult(
        run_id=run.id,
        status=cast(AgentRunStatus, run.status),
        plan_version=run.current_plan_version,
        failure_code=run.failure_code,
        missing_fields=[],
    )


@router.get("/requests/{run_id}/clarification", response_model=ClarificationView)
async def clarification(run_id: UUID, auth: Auth, db: Db) -> ClarificationView:
    return await saved_clarification(db, auth.session, run_id)


@router.post("/requests/{run_id}/correction", response_model=PlanningResult)
async def correction(
    run_id: UUID, payload: IntakeCorrection, request: Request, auth: Auth, db: Db
) -> PlanningResult:
    operator(auth, request)
    return await correct_intake(db, auth.session, run_id, payload)


@router.post("/customers/{customer_id}/profile-changes", response_model=PlanningResult)
@router.patch("/customers/{customer_id}", response_model=PlanningResult)
async def profile_change(
    customer_id: UUID, payload: ProfileChangeArguments, request: Request, auth: Auth, db: Db
) -> PlanningResult:
    operator(auth, request)
    return await operations.profile_change(
        customer_id=customer_id, payload=payload, actor=auth.session, db=db
    )


@router.delete("/customers/{customer_id}", response_model=PlanningResult)
async def delete_customer(
    customer_id: UUID, payload: RevisionInput, request: Request, auth: Auth, db: Db
) -> PlanningResult:
    operator(auth, request)
    return await operations.delete_customer(
        customer_id, payload.expected_revision, auth.session, db
    )


@router.delete("/customers/{customer_id}/tasks/{task_id}", response_model=PlanningResult)
async def delete_task(
    customer_id: UUID, task_id: UUID, payload: RevisionInput, request: Request, auth: Auth, db: Db
) -> PlanningResult:
    operator(auth, request)
    return await operations.delete_task(
        customer_id, task_id, payload.expected_revision, auth.session, db
    )


@router.post("/customers/{customer_id}/task-changes", response_model=PlanningResult)
async def task_change(
    customer_id: UUID, payload: TaskChangeArguments, request: Request, auth: Auth, db: Db
) -> PlanningResult:
    operator(auth, request)
    return await operations.task_change(
        customer_id=customer_id, payload=payload, actor=auth.session, db=db
    )


@router.post("/imports", response_model=ImportView)
async def create_import(payload: CsvInput, request: Request, auth: Auth, db: Db) -> ImportView:
    operator(auth, request)
    return await operations.create_import(payload=payload, actor=auth.session, db=db)


@router.get("/imports")
async def list_imports(auth: Auth, db: Db) -> list[dict[str, object]]:
    return await operations.list_imports(actor=auth.session, db=db)


@router.get("/imports/{import_id}", response_model=ImportView)
async def read_import(import_id: UUID, auth: Auth, db: Db) -> ImportView:
    return await operations.read_import(import_id=import_id, actor=auth.session, db=db)


@router.post("/imports/{import_id}/rows/{row_id}", response_model=ImportView)
async def correct_row(
    import_id: UUID, row_id: UUID, payload: RowCorrection, request: Request, auth: Auth, db: Db
) -> ImportView:
    operator(auth, request)
    return await operations.correct_row(
        import_id=import_id, row_id=row_id, payload=payload, actor=auth.session, db=db
    )


@router.post("/imports/{import_id}/rows/{row_id}/plan", response_model=PlanningResult)
async def plan_row(
    import_id: UUID, row_id: UUID, payload: RowPlanning, request: Request, auth: Auth, db: Db
) -> PlanningResult:
    operator(auth, request)
    return await operations.plan_row(
        import_id=import_id, row_id=row_id, payload=payload, actor=auth.session, db=db
    )


@router.get("/requests/{run_id}/versions")
async def versions(run_id: UUID, auth: Auth, db: Db) -> list[dict[str, object]]:
    return await queries.versions(run_id=run_id, actor=auth.session, db=db)


@router.get("/requests/{run_id}/comparison")
async def comparison(
    run_id: UUID, auth: Auth, db: Db, version: Annotated[int, Query(ge=1)]
) -> dict[str, object]:
    return await queries.comparison(run_id=run_id, actor=auth.session, db=db, version=version)


@router.get("/overview")
async def overview(
    auth: Auth, db: Db, start: date | None = None, end: date | None = None
) -> dict[str, object]:
    return await queries.overview(actor=auth.session, db=db, start=start, end=end)
