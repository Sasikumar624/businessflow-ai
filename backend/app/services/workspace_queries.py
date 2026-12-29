"""Authorized workspace read queries."""

from datetime import UTC, date, datetime, time, timedelta
from typing import Literal
from uuid import UUID

from sqlalchemy import Select, SQLColumnExpression, String, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.db.models import (
    Approval,
    Customer,
    EmailOutbox,
    Run,
    RunPlan,
    ToolReceipt,
    User,
    UserSession,
)
from app.db.workspace_models import OnboardingTask
from app.schemas.workspace import (
    CustomerPage,
    CustomerView,
    RunPage,
    RunView,
    TaskView,
)
from app.services.ownership import owned_run
from app.services.workspace import (
    customer_for_actor,
    customer_view,
    task_view,
    visible_scopes,
)


def date_filter[T](
    query: Select[T], column: SQLColumnExpression[datetime], start: date | None, end: date | None
) -> Select[T]:
    if start and end and (start > end):
        raise ApiError(422, "date_range_invalid", "Start date must not follow end date.")
    if start:
        query = query.where(column >= datetime.combine(start, time.min, UTC))
    if end:
        if end == date.max:
            query = query.where(column <= datetime.max.replace(tzinfo=UTC))
        else:
            query = query.where(column < datetime.combine(end + timedelta(days=1), time.min, UTC))
    return query


async def customers(
    actor: UserSession,
    db: AsyncSession,
    q: str = "",
    progress: Literal["all", "open_tasks", "overdue_tasks", "completed", "partial"] = "all",
    sort: Literal["newest", "oldest", "company", "activity"] = "newest",
    start: date | None = None,
    end: date | None = None,
    limit: int = 25,
    offset: int = 0,
    archived: bool = False,
) -> CustomerPage:
    query = date_filter(
        select(Customer).where(
            Customer.scope_id.in_(visible_scopes(actor)), Customer.archived.is_(archived)
        ),
        Customer.created_at,
        start,
        end,
    )
    if q:
        pattern = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        query = query.where(
            or_(
                *[
                    column.ilike(pattern, escape="\\")
                    for column in (
                        Customer.company_name,
                        Customer.contact_name,
                        Customer.contact_email,
                    )
                ]
            )
        )
    if progress in {"open_tasks", "overdue_tasks"}:
        query = query.where(
            Customer.id.in_(
                select(OnboardingTask.customer_id).where(
                    OnboardingTask.status != "DONE", OnboardingTask.archived.is_(False)
                )
            )
        )
        if progress == "overdue_tasks":
            query = query.where(
                Customer.id.in_(
                    select(OnboardingTask.customer_id).where(
                        OnboardingTask.status != "DONE",
                        OnboardingTask.archived.is_(False),
                        OnboardingTask.due_date < datetime.now(UTC).date(),
                    )
                )
            )
    if progress in {"completed", "partial"}:
        query = query.where(
            Customer.id.in_(
                select(ToolReceipt.record_id)
                .join(Run, Run.id == ToolReceipt.run_id)
                .where(
                    ToolReceipt.step_id == "create_customer",
                    Run.status == "COMPLETED"
                    if progress == "completed"
                    else Run.status != "COMPLETED",
                )
            )
        )
    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    ordering = (
        Customer.created_at.asc()
        if sort == "oldest"
        else Customer.company_name.asc()
        if sort == "company"
        else Customer.created_at.desc()
    )
    if sort == "activity":
        latest = (
            select(func.max(Run.created_at))
            .join(
                RunPlan,
                (RunPlan.run_id == Run.id) & (RunPlan.plan_version == Run.current_plan_version),
            )
            .outerjoin(ToolReceipt, ToolReceipt.run_id == Run.id)
            .where(
                or_(
                    ToolReceipt.record_id == Customer.id,
                    RunPlan.normalized_request["change"]["customer_id"].astext
                    == cast(Customer.id, String),
                )
            )
            .correlate(Customer)
            .scalar_subquery()
        )
        ordering = latest.desc().nullslast()
    rows = list(await db.scalars(query.order_by(ordering, Customer.id).offset(offset).limit(limit)))
    return CustomerPage(
        items=[await customer_view(db, c) for c in rows],
        total=total or 0,
        limit=limit,
        offset=offset,
    )


async def customer_detail(customer_id: UUID, actor: UserSession, db: AsyncSession) -> CustomerView:
    return await customer_view(db, await customer_for_actor(db, actor, customer_id))


async def customer_tasks(customer_id: UUID, actor: UserSession, db: AsyncSession) -> list[TaskView]:
    await customer_for_actor(db, actor, customer_id)
    return [
        task_view(t)
        for t in await db.scalars(
            select(OnboardingTask)
            .where(OnboardingTask.customer_id == customer_id, OnboardingTask.archived.is_(False))
            .order_by(OnboardingTask.due_date.asc().nullslast(), OnboardingTask.id)
            .limit(200)
        )
    ]


async def customer_drafts(
    customer_id: UUID, actor: UserSession, db: AsyncSession
) -> list[dict[str, object]]:
    await customer_for_actor(db, actor, customer_id)
    rows = await db.scalars(
        select(EmailOutbox)
        .where(EmailOutbox.customer_id == customer_id)
        .order_by(EmailOutbox.created_at.desc())
        .limit(50)
    )
    return [
        {
            "id": str(r.id),
            "recipient": r.recipient,
            "subject": r.subject,
            "body": r.body,
            "status": "DRAFT",
            "run_id": str(r.run_id),
            "delivery_enabled": False,
        }
        for r in rows
    ]


async def requests(
    actor: UserSession,
    db: AsyncSession,
    status: str | None = None,
    mode: Literal["live", "replay"] | None = None,
    kind: Literal["all", "onboarding", "customer_change"] = "all",
    start: date | None = None,
    end: date | None = None,
    customer_id: UUID | None = None,
    limit: int = 25,
    offset: int = 0,
) -> RunPage:
    query = select(Run).join(UserSession, Run.session_id == UserSession.id)
    if actor.role == "approver":
        query = query.where(UserSession.role == "operator", UserSession.user_id.is_not(None))
    elif actor.role == "operator":
        query = query.where(UserSession.role == "operator", UserSession.user_id == actor.user_id)
    else:
        query = query.where(Run.session_id == actor.id)
    if kind != "all":
        change_ids = select(RunPlan.run_id).where(RunPlan.normalized_request["change"].is_not(None))
        query = query.where(
            Run.id.in_(change_ids) if kind == "customer_change" else Run.id.not_in(change_ids)
        )
    if status:
        query = query.where(Run.status == status)
    if mode:
        query = query.where(Run.mode == mode)
    if customer_id:
        await customer_for_actor(db, actor, customer_id)
        related = select(ToolReceipt.run_id).where(ToolReceipt.record_id == customer_id)
        task_related = select(ToolReceipt.run_id).where(
            ToolReceipt.record_id.in_(
                select(OnboardingTask.id).where(OnboardingTask.customer_id == customer_id)
            )
        )
        query = query.where(
            or_(
                Run.id.in_(related),
                Run.id.in_(task_related),
                Run.id.in_(
                    select(RunPlan.run_id).where(
                        RunPlan.normalized_request["change"]["customer_id"].astext
                        == str(customer_id)
                    )
                ),
            )
        )
    query = date_filter(query, Run.created_at, start, end)
    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    rows = list(
        await db.scalars(
            query.order_by(Run.created_at.desc(), Run.id.desc()).offset(offset).limit(limit)
        )
    )
    items = []
    for row in rows:
        owner = await db.get(UserSession, row.session_id)
        user = await db.get(User, owner.user_id) if owner and owner.user_id else None
        plan = await db.scalar(
            select(RunPlan).where(
                RunPlan.run_id == row.id, RunPlan.plan_version == row.current_plan_version
            )
        )
        items.append(
            RunView(
                run_id=row.id,
                company_name=str(plan.normalized_request.get("company_name", "Needs information"))
                if plan
                else "Needs information",
                requester=user.username if user else "Replay demo",
                status=row.status,
                mode=row.mode,
                kind="customer_change"
                if plan and plan.normalized_request.get("change")
                else "onboarding",
                created_at=row.created_at.isoformat(),
                plan_version=row.current_plan_version,
                failure_code=row.failure_code,
            )
        )
    return RunPage(items=items, total=total or 0, limit=limit, offset=offset)


async def duplicates(actor: UserSession, db: AsyncSession, email: str) -> CustomerPage:
    rows = list(
        await db.scalars(
            select(Customer)
            .where(
                Customer.scope_id.in_(visible_scopes(actor)),
                Customer.contact_email == email.strip().lower(),
            )
            .order_by(Customer.created_at)
            .limit(50)
        )
    )
    return CustomerPage(
        items=[await customer_view(db, c) for c in rows], total=len(rows), limit=50, offset=0
    )


async def accessible_plan_run(db: AsyncSession, actor: UserSession, run_id: UUID) -> Run:
    if actor.role == "approver":
        row = await db.scalar(
            select(Run)
            .join(UserSession, Run.session_id == UserSession.id)
            .where(
                Run.id == run_id, UserSession.role == "operator", UserSession.user_id.is_not(None)
            )
        )
    else:
        row = await owned_run(db, actor.id, run_id)
    if row is None:
        raise ApiError(404, "run_unavailable", "Request unavailable.")
    return row


async def versions(run_id: UUID, actor: UserSession, db: AsyncSession) -> list[dict[str, object]]:
    await accessible_plan_run(db, actor, run_id)
    rows = await db.scalars(
        select(RunPlan)
        .where(RunPlan.run_id == run_id)
        .order_by(RunPlan.plan_version.desc())
        .limit(50)
    )
    return [
        {
            "version": p.plan_version,
            "hash": p.plan_hash.hex(),
            "created_at": p.created_at.isoformat(),
        }
        for p in rows
    ]


def flatten(value: object, path: str = "") -> dict[str, object]:
    result: dict[str, object] = {}
    if isinstance(value, dict):
        for key, nested in value.items():
            result.update(flatten(nested, f"{path}/{key}"))
    elif isinstance(value, list):
        for i, nested in enumerate(value):
            result.update(flatten(nested, f"{path}/{i + 1}"))
    else:
        result[path] = value
    return result


async def comparison(
    run_id: UUID, actor: UserSession, db: AsyncSession, version: int
) -> dict[str, object]:
    run = await accessible_plan_run(db, actor, run_id)
    selected = await db.scalar(
        select(RunPlan).where(RunPlan.run_id == run.id, RunPlan.plan_version == version)
    )
    if selected is None:
        raise ApiError(404, "version_unavailable", "Plan version unavailable.")
    previous = await db.scalar(
        select(RunPlan)
        .where(RunPlan.run_id == run.id, RunPlan.plan_version < version)
        .order_by(RunPlan.plan_version.desc())
        .limit(1)
    )
    before = (
        flatten({"request": previous.normalized_request, "plan": previous.plan_json})
        if previous
        else {}
    )
    after = flatten({"request": selected.normalized_request, "plan": selected.plan_json})
    decision = await db.scalar(
        select(Approval).where(Approval.run_id == run.id, Approval.plan_version == version)
    )
    return {
        "version": version,
        "previous_version": previous.plan_version if previous else None,
        "hash": selected.plan_hash.hex(),
        "is_current": run.current_plan_version == version,
        "decision": decision.decision if decision else None,
        "reason": decision.reason if decision else None,
        "changes": [
            {
                "field": key,
                "kind": "added"
                if key not in before
                else "removed"
                if key not in after
                else "changed",
                "before": before.get(key),
                "after": after.get(key),
            }
            for key in sorted(before.keys() | after.keys())
            if key not in before or key not in after or before[key] != after[key]
        ],
    }


async def overview(
    actor: UserSession, db: AsyncSession, start: date | None = None, end: date | None = None
) -> dict[str, object]:
    counts: dict[str, object] = {}
    for state in ("WAITING_APPROVAL", "NEEDS_INPUT", "FAILED", "COMPLETED"):
        page = await requests(
            actor=actor,
            db=db,
            status=state,
            kind="onboarding" if state == "COMPLETED" else "all",
            start=start,
            end=end,
            limit=1,
            offset=0,
        )
        counts[state] = page.total
    customer_query = date_filter(
        select(Customer.id).where(
            Customer.scope_id.in_(visible_scopes(actor)), Customer.archived.is_(False)
        ),
        Customer.created_at,
        start,
        end,
    )
    counts["customers"] = (
        await db.scalar(select(func.count()).select_from(customer_query.subquery())) or 0
    )
    tasks = select(OnboardingTask).where(
        OnboardingTask.customer_id.in_(customer_query),
        OnboardingTask.status != "DONE",
        OnboardingTask.archived.is_(False),
    )
    counts["open_tasks"] = await db.scalar(select(func.count()).select_from(tasks.subquery())) or 0
    counts["overdue_tasks"] = (
        await db.scalar(
            select(func.count()).select_from(
                tasks.where(OnboardingTask.due_date < datetime.now(UTC).date()).subquery()
            )
        )
        or 0
    )
    recent = await requests(actor=actor, db=db, start=start, end=end, limit=5, offset=0)
    return {
        "counts": counts,
        "recent": [r.model_dump(mode="json") for r in recent.items],
        "date_basis": "Request creation dates; customer/task counts use customer creation dates",
        "timezone": "UTC",
    }
