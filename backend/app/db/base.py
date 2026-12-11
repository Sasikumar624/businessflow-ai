"""Declarative base and model registration for Alembic autogeneration."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class for application-owned SQLAlchemy tables."""
