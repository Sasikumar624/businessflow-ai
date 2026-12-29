"""Typed workspace business effects; called only inside the MCP policy transaction."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Customer, UserSession
from app.db.workspace_models import OnboardingTask
from app.schemas.workspace import ProfileChangeArguments, TaskChangeArguments, WorkspaceContext


async def initialize_workspace(
    db: AsyncSession, customer: Customer, context: WorkspaceContext | None
) -> list[str]:
    if context is None:
        return []
    customer.profile = context.profile.model_dump(mode="json")
    created = []
    for task in context.tasks:
        row = OnboardingTask(
            customer_id=customer.id,
            scope_id=customer.scope_id,
            **task.model_dump(),
            revision=1,
        )
        db.add(row)
        created.append(row)
    await db.flush()
    return [str(row.id) for row in created]


async def apply_workspace_change(
    db: AsyncSession,
    scope_id: UUID,
    args: ProfileChangeArguments | TaskChangeArguments,
) -> tuple[str, UUID, dict[str, object]]:
    customer = await db.scalar(
        select(Customer)
        .where(Customer.id == args.customer_id, Customer.scope_id == scope_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if customer is None or customer.archived:
        raise ValueError("Customer unavailable")
    if isinstance(args, ProfileChangeArguments):
        if customer.revision != args.expected_revision:
            raise ValueError("Stale customer revision")
        if args.details:
            owner_id = await db.scalar(
                select(UserSession.user_id)
                .where(UserSession.scope_id == scope_id, UserSession.role == "operator")
                .limit(1)
            )
            scopes = select(UserSession.scope_id).where(UserSession.user_id == owner_id)
            duplicate = await db.scalar(
                select(Customer.id)
                .where(
                    Customer.id != customer.id,
                    Customer.contact_email == args.details.contact_email,
                    Customer.scope_id.in_(scopes) if owner_id else Customer.scope_id == scope_id,
                )
                .limit(1)
            )
            if duplicate:
                raise ValueError("Duplicate customer email")
            for key, value in args.details.model_dump().items():
                setattr(customer, key, value)
        if args.archive:
            customer.archived = True
        customer.profile = args.profile.model_dump(mode="json")
        customer.revision += 1
        return (
            "customers",
            customer.id,
            {
                "revision": customer.revision,
                "profile": customer.profile,
                "customer": customer_state(customer),
            },
        )
    if args.task_id is None:
        from sqlalchemy import func

        count = await db.scalar(
            select(func.count())
            .select_from(OnboardingTask)
            .where(OnboardingTask.customer_id == customer.id)
        )
        if count and count >= 200:
            raise ValueError("Task storage limit reached")
        if args.expected_revision != 0 or args.archive:
            raise ValueError("New tasks require revision zero")
        task = OnboardingTask(customer_id=customer.id, scope_id=scope_id, **args.task.model_dump())
        db.add(task)
    else:
        existing_task = await db.scalar(
            select(OnboardingTask)
            .where(
                OnboardingTask.id == args.task_id,
                OnboardingTask.customer_id == customer.id,
                OnboardingTask.scope_id == scope_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if (
            existing_task is None
            or existing_task.archived
            or existing_task.revision != args.expected_revision
        ):
            raise ValueError("Stale task revision")
        task = existing_task
        if args.archive:
            task.archived = True
        for key, value in args.task.model_dump().items():
            setattr(task, key, value)
        task.revision += 1
    await db.flush()
    return (
        "onboarding_tasks",
        task.id,
        {
            "revision": task.revision,
            "task": args.task.model_dump(mode="json"),
            "archived": task.archived,
        },
    )


def customer_state(customer: Customer) -> dict[str, object]:
    """Snapshot mutable customer fields for exact revision verification."""
    return {
        "company_name": customer.company_name,
        "contact_name": customer.contact_name,
        "contact_email": customer.contact_email,
        "archived": customer.archived,
        "profile": customer.profile,
    }
