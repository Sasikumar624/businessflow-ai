"""Workspace configuration and approved proposal orchestration."""

from typing import Literal, cast
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.checkpoints import open_postgres_checkpointer
from app.agent.graph import build_planning_graph
from app.agent.state import AgentRunStatus
from app.core.config import get_settings
from app.core.errors import ApiError
from app.db.models import Run, RunPlan, User, UserSession
from app.db.workspace_models import CustomerImport, CustomerImportRow, OnboardingTask
from app.llm.base import ProviderResult
from app.schemas.planning import (
    CreateCustomerArguments,
    CreateCustomerStep,
    NormalizedRequest,
    OnboardingInput,
    ProfileChangeStep,
    ProposedPlan,
    TaskChangeStep,
)
from app.schemas.workspace import (
    CsvInput,
    CustomerCreate,
    CustomerProfile,
    ImportView,
    PlanningResult,
    ProfileChangeArguments,
    RowCorrection,
    RowPlanning,
    TaskChangeArguments,
    TaskValues,
    TemplateInput,
    TemplateView,
    WorkspaceContext,
)
from app.schemas.workspace_intake import WorkspaceIntake
from app.services.intake_submissions import reserve_intake
from app.services.ownership import duplicate_customer, owned_run
from app.services.runs import (
    RunStateConflictError,
    RunUnavailableError,
    SessionUnavailableError,
    plan_or_replan_run,
    plan_private_intake,
)
from app.services.workspace import (
    accessible_import,
    customer_for_actor,
    import_view,
    parse_csv,
    save_template,
    template_context,
    templates,
)


async def list_templates(actor: UserSession, db: AsyncSession) -> list[TemplateView]:
    return await templates(db, actor)


async def create_template(
    payload: TemplateInput, actor: UserSession, db: AsyncSession
) -> TemplateView:
    return await save_template(db, actor, payload, None)


async def version_template(
    template_id: UUID, payload: TemplateInput, actor: UserSession, db: AsyncSession
) -> TemplateView:
    return await save_template(db, actor, payload, template_id)


async def plan_intake(
    payload: WorkspaceIntake,
    actor: UserSession,
    db: AsyncSession,
    run_id: UUID | None = None,
    expected_version: int | None = None,
    reserve_submission: bool = False,
) -> PlanningResult:
    settings = get_settings()
    if (
        actor.mode != "live"
        or settings.llm_mode != "live"
        or (not settings.llm_live_enabled)
        or (not settings.groq_api_key)
        or (not settings.database_url)
    ):
        raise ApiError(
            403,
            "private_live_required",
            "Enable private live planning before submitting custom customers.",
        )
    template, context = await template_context(db, actor, payload.template_id, payload.profile)
    if payload.follow_up_run_id:
        source = await owned_run(db, actor.id, payload.follow_up_run_id)
        source_plan = (
            await db.scalar(
                select(RunPlan).where(
                    RunPlan.run_id == source.id,
                    RunPlan.plan_version == source.current_plan_version,
                )
            )
            if source is not None and source.status == "REJECTED"
            else None
        )
        if source_plan is None or source_plan.normalized_request.get("change") is not None:
            raise ApiError(
                409,
                "follow_up_unavailable",
                "Follow-ups require your own rejected onboarding request. "
                "Propose profile or task changes from the saved customer instead.",
            )
        context.follow_up_run_id = source_plan.run_id

    intake = OnboardingInput.model_validate(
        {
            **payload.model_dump(
                exclude={
                    "synthetic_confirmed",
                    "template_id",
                    "profile",
                    "follow_up_run_id",
                    "submission_id",
                }
            ),
            "workspace": context.model_dump(mode="json"),
            "requested_actions": template.actions,
        }
    )
    if reserve_submission:
        reserved, created = await reserve_intake(db, actor, payload)
        run_id = reserved.id
        expected_version = 0
        if not created and reserved.status != "QUEUED":
            return PlanningResult(
                run_id=reserved.id,
                status=cast(AgentRunStatus, reserved.status),
                plan_version=reserved.current_plan_version,
                failure_code=reserved.failure_code,
                missing_fields=[],
            )
    try:
        run, result = await plan_private_intake(
            db,
            session_id=actor.id,
            scope_id=actor.scope_id,
            onboarding_input=intake,
            database_url=settings.database_url,
            run_id=run_id,
            expected_version=expected_version,
        )
    except RunStateConflictError as error:
        if reserve_submission and run_id:
            await db.rollback()
            current = await owned_run(db, actor.id, run_id)
            if current is not None:
                return PlanningResult(
                    run_id=current.id,
                    status=cast(AgentRunStatus, current.status),
                    plan_version=current.current_plan_version,
                    failure_code=current.failure_code,
                    missing_fields=[],
                )
        raise ApiError(
            409, "run_state_conflict", "Reload the request before planning again."
        ) from error
    except (RunUnavailableError, SessionUnavailableError) as error:
        raise ApiError(
            404, "run_unavailable", "The request or operator session is unavailable."
        ) from error
    return PlanningResult(
        run_id=run.id,
        status=result["status"],
        plan_version=result.get("plan_version"),
        failure_code=result.get("failure_code"),
        missing_fields=result.get("missing_fields", []),
    )


async def intake(payload: WorkspaceIntake, actor: UserSession, db: AsyncSession) -> PlanningResult:
    return await plan_intake(payload, actor, db, reserve_submission=True)


async def create_customer_proposal(
    payload: CustomerCreate, actor: UserSession, db: AsyncSession
) -> PlanningResult:
    """Prepare a human-authored customer-only plan without consuming model quota."""
    intake = WorkspaceIntake(
        **payload.model_dump(exclude={"profile"}),
        profile=payload.profile,
        template_id="customer-only",
        requested_actions=["create_customer"],
    )
    run, created = await reserve_intake(db, actor, intake)
    mode = cast(Literal["live", "replay"], actor.mode)
    if not created and run.status != "QUEUED":
        return PlanningResult(
            run_id=run.id,
            status=cast(AgentRunStatus, run.status),
            mode=mode,
            plan_version=run.current_plan_version,
            failure_code=run.failure_code,
            missing_fields=[],
        )
    settings = get_settings()
    if not settings.database_url:
        raise ApiError(503, "database_unavailable", "Workflow storage is unavailable.")
    context = WorkspaceContext(
        profile=payload.profile, template_id="customer-only", template_version=1
    )
    request = OnboardingInput(
        company_name=payload.company_name,
        contact_name=payload.contact_name,
        contact_email=payload.contact_email,
        consent_confirmed=True,
        requested_actions=["create_customer"],
        workspace=context,
    )

    async def planner(normalized: NormalizedRequest) -> ProviderResult:
        return ProviderResult(
            plan=ProposedPlan(
                steps=[
                    CreateCustomerStep(
                        tool="create_customer",
                        arguments=CreateCustomerArguments(
                            company_name=normalized.company_name,
                            contact_name=normalized.contact_name,
                            contact_email=normalized.contact_email,
                        ),
                    )
                ]
            ),
            mode=mode,
            model="human-authored",
            prompt_version="manual-customer-v1",
            latency_ms=0,
            input_tokens=None,
            output_tokens=None,
        )

    async def duplicate(scope: UUID, email: str) -> bool:
        return await duplicate_customer(db, scope, email)

    async with open_postgres_checkpointer(settings.database_url) as saver:
        graph = build_planning_graph(
            expected_scope_id=actor.scope_id,
            expected_mode=mode,
            duplicate_email_lookup=duplicate,
            planner=planner,
            checkpointer=saver,
        )
        try:
            result = await plan_or_replan_run(
                db,
                session_id=actor.id,
                run_id=run.id,
                onboarding_input=request,
                graph=graph,
                expected_version=0,
            )
        except RunStateConflictError as error:
            raise ApiError(
                409, "submission_in_progress", "Reload this submission before retrying."
            ) from error
    return PlanningResult(
        run_id=run.id,
        status=result["status"],
        mode=mode,
        plan_version=result.get("plan_version"),
        failure_code=result.get("failure_code"),
        missing_fields=result.get("missing_fields", []),
    )


async def profile_change(
    customer_id: UUID, payload: ProfileChangeArguments, actor: UserSession, db: AsyncSession
) -> PlanningResult:
    if payload.customer_id != customer_id:
        raise ApiError(422, "customer_mismatch", "The selected customer does not match the change.")
    return await propose_change(db, actor, payload)


async def task_change(
    customer_id: UUID, payload: TaskChangeArguments, actor: UserSession, db: AsyncSession
) -> PlanningResult:
    if payload.customer_id != customer_id:
        raise ApiError(422, "customer_mismatch", "The selected customer does not match the change.")
    return await propose_change(db, actor, payload)


async def delete_customer(
    customer_id: UUID, expected_revision: int, actor: UserSession, db: AsyncSession
) -> PlanningResult:
    customer = await customer_for_actor(db, actor, customer_id)
    return await propose_change(
        db,
        actor,
        ProfileChangeArguments(
            customer_id=customer.id,
            expected_revision=expected_revision,
            profile=CustomerProfile.model_validate(customer.profile),
            archive=True,
        ),
    )


async def delete_task(
    customer_id: UUID, task_id: UUID, expected_revision: int, actor: UserSession, db: AsyncSession
) -> PlanningResult:
    await customer_for_actor(db, actor, customer_id)
    task = await db.scalar(
        select(OnboardingTask).where(
            OnboardingTask.id == task_id,
            OnboardingTask.customer_id == customer_id,
        )
    )
    if task is None:
        raise ApiError(404, "task_unavailable", "Task unavailable.")
    return await propose_change(
        db,
        actor,
        TaskChangeArguments(
            customer_id=customer_id,
            task_id=task.id,
            expected_revision=expected_revision,
            task=TaskValues.model_validate(
                {key: getattr(task, key) for key in TaskValues.model_fields}
            ),
            archive=True,
        ),
    )


async def propose_change(
    db: AsyncSession, actor: UserSession, payload: ProfileChangeArguments | TaskChangeArguments
) -> PlanningResult:
    customer = await customer_for_actor(db, actor, payload.customer_id)
    if customer.archived:
        raise ApiError(409, "customer_archived", "Archived customers are read-only.")
    step: ProfileChangeStep | TaskChangeStep
    mode = cast(Literal["live", "replay"], actor.mode)
    if isinstance(payload, ProfileChangeArguments):
        if payload.expected_revision != customer.revision:
            raise ApiError(
                409, "revision_conflict", "Reload this customer before proposing a change."
            )
        step = ProfileChangeStep(tool="update_customer_profile", arguments=payload)
    else:
        if payload.task_id:
            task = await db.scalar(
                select(OnboardingTask).where(
                    OnboardingTask.id == payload.task_id, OnboardingTask.customer_id == customer.id
                )
            )
            if task is None or task.archived or task.revision != payload.expected_revision:
                raise ApiError(
                    409, "revision_conflict", "Reload this task before proposing a change."
                )
        elif payload.expected_revision != 0 or payload.archive:
            raise ApiError(422, "revision_conflict", "New tasks use revision zero.")
        step = TaskChangeStep(tool="apply_onboarding_task", arguments=payload)
    before = WorkspaceContext(profile=CustomerProfile.model_validate(customer.profile))
    if isinstance(payload, TaskChangeArguments) and payload.task_id:
        current_task = await db.get(OnboardingTask, payload.task_id)
        if current_task:
            before.tasks = [
                TaskValues.model_validate(
                    {key: getattr(current_task, key) for key in TaskValues.model_fields}
                )
            ]
    normalized = NormalizedRequest(
        workspace=before,
        company_name=customer.company_name,
        contact_name=customer.contact_name,
        contact_email=customer.contact_email,
        consent_confirmed=True,
        requested_actions=[step.tool],
        change=payload,
    )
    proposed = ProposedPlan(steps=[step])
    settings = get_settings()
    if not settings.database_url:
        raise ApiError(503, "database_unavailable", "Workflow storage is unavailable.")
    original_owner = await db.scalar(
        select(UserSession)
        .where(
            UserSession.scope_id == customer.scope_id,
            UserSession.user_id == actor.user_id,
            UserSession.role == "operator",
        )
        .limit(1)
    )
    if original_owner is None:
        raise ApiError(404, "customer_unavailable", "Customer ownership is unavailable.")

    async def planner(_: NormalizedRequest) -> ProviderResult:
        return ProviderResult(
            plan=proposed,
            mode=mode,
            model="human-authored",
            prompt_version="workspace-change-v2",
            latency_ms=0,
            input_tokens=None,
            output_tokens=None,
        )

    async def duplicate(_: UUID, __: str) -> bool:
        return False

    async with open_postgres_checkpointer(settings.database_url) as saver:
        await saver.aget_tuple({"configurable": {"thread_id": str(UUID(int=0))}})
        run = Run(session_id=original_owner.id, mode=actor.mode)
        db.add(run)
        await db.commit()
        graph = build_planning_graph(
            expected_scope_id=customer.scope_id,
            expected_mode=mode,
            duplicate_email_lookup=duplicate,
            planner=planner,
            checkpointer=saver,
        )
        result = await plan_or_replan_run(
            db, session_id=actor.id, run_id=run.id, onboarding_input=normalized, graph=graph
        )
    return PlanningResult(
        run_id=run.id,
        status=result["status"],
        mode=mode,
        plan_version=result.get("plan_version"),
        failure_code=result.get("failure_code"),
        missing_fields=[],
    )


async def create_import(payload: CsvInput, actor: UserSession, db: AsyncSession) -> ImportView:
    await db.scalar(select(User.id).where(User.id == actor.user_id).with_for_update())
    count = await db.scalar(
        select(func.count())
        .select_from(CustomerImport)
        .where(CustomerImport.owner_user_id == actor.user_id)
    )
    if count and count >= 20:
        raise ApiError(
            429,
            "import_storage_limit",
            "This account has reached its 20-import sandbox storage limit.",
        )
    rows = parse_csv(payload.content)
    batch = CustomerImport(owner_user_id=actor.user_id, filename=payload.filename)
    db.add(batch)
    await db.flush()
    for number, values in enumerate(rows, 2):
        db.add(CustomerImportRow(import_id=batch.id, row_number=number, values=values))
    await db.commit()
    return await import_view(db, actor, batch)


async def list_imports(actor: UserSession, db: AsyncSession) -> list[dict[str, object]]:
    if actor.role != "operator":
        raise ApiError(403, "operator_required", "A private operator is required.")
    rows = await db.scalars(
        select(CustomerImport)
        .where(CustomerImport.owner_user_id == actor.user_id)
        .order_by(CustomerImport.created_at.desc())
        .limit(50)
    )
    return [
        {"id": str(r.id), "filename": r.filename, "created_at": r.created_at.isoformat()}
        for r in rows
    ]


async def read_import(import_id: UUID, actor: UserSession, db: AsyncSession) -> ImportView:
    return await import_view(db, actor, await accessible_import(db, actor, import_id))


async def correct_row(
    import_id: UUID, row_id: UUID, payload: RowCorrection, actor: UserSession, db: AsyncSession
) -> ImportView:
    batch = await accessible_import(db, actor, import_id)
    row = await db.scalar(
        select(CustomerImportRow)
        .where(CustomerImportRow.id == row_id, CustomerImportRow.import_id == batch.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if row is None or row.run_id is not None or row.revision != payload.expected_revision:
        raise ApiError(
            409, "import_row_conflict", "Reload the row. Planned rows cannot be edited here."
        )
    normalized_values = payload.model_dump(mode="json", exclude={"excluded", "expected_revision"})
    normalized_values["contact_email"] = payload.contact_email.strip().lower()
    normalized_values["company_name"] = " ".join(payload.company_name.split())
    normalized_values["contact_name"] = " ".join(payload.contact_name.split())
    row.values = normalized_values
    row.excluded = payload.excluded
    row.revision += 1
    await db.commit()
    return await import_view(db, actor, batch)


async def plan_row(
    import_id: UUID, row_id: UUID, payload: RowPlanning, actor: UserSession, db: AsyncSession
) -> PlanningResult:
    batch = await accessible_import(db, actor, import_id)
    view = await import_view(db, actor, batch)
    selected = next((r for r in view.rows if r.id == row_id), None)
    if selected is None:
        raise ApiError(404, "import_row_unavailable", "Import row unavailable.")
    existing_run = None
    if selected.run_id:
        existing_run = await owned_run(db, actor.id, selected.run_id)
        if existing_run is None:
            raise ApiError(404, "run_unavailable", "Linked request unavailable.")
        if not payload.retry_planning:
            return PlanningResult(
                run_id=existing_run.id,
                status=cast(AgentRunStatus, existing_run.status),
                plan_version=existing_run.current_plan_version,
                failure_code=existing_run.failure_code,
                missing_fields=[],
            )
        if existing_run.status != "QUEUED" and (
            not (
                existing_run.status == "FAILED"
                and existing_run.failure_stage in {"prepare", "plan", "validate"}
            )
        ):
            raise ApiError(
                409,
                "planning_retry_forbidden",
                "Only queued or failed planning requests can be retried here.",
            )
    if selected.excluded or selected.errors:
        raise ApiError(409, "import_row_invalid", "Correct or include this row before planning.")
    values = selected.values
    intake_payload = WorkspaceIntake(
        company_name=str(values.get("company_name", "")),
        contact_name=str(values.get("contact_name", "")),
        contact_email=str(values.get("contact_email", "")),
        synthetic_confirmed=True,
        consent_confirmed=True,
        template_id=str(values.get("template_id", "standard")),
        profile=CustomerProfile.model_validate(
            {
                k: values.get(k, "English" if k == "preferred_language" else "")
                for k in CustomerProfile.model_fields
            }
        ),
    )
    settings = get_settings()
    if (
        not settings.database_url
        or settings.llm_mode != "live"
        or (not settings.llm_live_enabled)
        or (actor.mode != "live")
    ):
        raise ApiError(403, "private_live_required", "Enable private live planning first.")
    if existing_run is not None:
        return await plan_intake(intake_payload, actor, db, existing_run.id)
    row = await db.scalar(
        select(CustomerImportRow)
        .where(CustomerImportRow.id == row_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if row is None or row.revision != selected.revision or row.run_id:
        raise ApiError(409, "import_row_conflict", "Reload this import row.")
    run = Run(session_id=actor.id, mode="live")
    db.add(run)
    await db.flush()
    row.run_id = run.id
    await db.commit()
    return await plan_intake(intake_payload, actor, db, run.id)
