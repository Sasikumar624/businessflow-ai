"""Workspace configuration and approved customer-task storage."""

from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class OnboardingTask(Base):
    __tablename__ = "onboarding_tasks"
    __table_args__ = (
        CheckConstraint("revision >= 1", name="ck_onboarding_task_revision"),
        CheckConstraint(
            "status IN ('TODO','IN_PROGRESS','DONE')", name="ck_onboarding_task_status"
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    customer_id: Mapped[UUID] = mapped_column(ForeignKey("customers.id"), index=True)
    scope_id: Mapped[UUID] = mapped_column(index=True)
    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="TODO")
    completion_note: Mapped[str] = mapped_column(Text, default="")
    archived: Mapped[bool] = mapped_column(nullable=False, default=False, server_default="false")
    revision: Mapped[int] = mapped_column(Integer, default=1)


class OnboardingTemplate(Base):
    __tablename__ = "onboarding_templates"
    __table_args__ = (UniqueConstraint("owner_user_id", "name", "version"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    family_id: Mapped[UUID] = mapped_column(index=True)
    name: Mapped[str] = mapped_column(String(100))
    version: Mapped[int] = mapped_column(Integer)
    definition: Mapped[dict[str, object]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CustomerImport(Base):
    __tablename__ = "customer_imports"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    filename: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CustomerImportRow(Base):
    __tablename__ = "customer_import_rows"
    __table_args__ = (UniqueConstraint("import_id", "row_number"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    import_id: Mapped[UUID] = mapped_column(ForeignKey("customer_imports.id"), index=True)
    row_number: Mapped[int] = mapped_column(Integer)
    values: Mapped[dict[str, object]] = mapped_column(JSON)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    excluded: Mapped[bool] = mapped_column(default=False)
    run_id: Mapped[UUID | None] = mapped_column(ForeignKey("runs.id"), nullable=True, unique=True)
