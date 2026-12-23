"""Declarative base for SQLAlchemy 2.x ORM models."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class for all mapped models.

    Domain models (profiles, orders, menu items, ...) are intentionally
    **not** defined in M0.4 — business tables are out of scope for the
    infrastructure milestone (see docs/M0.4_SUPABASE_INTEGRATION_REPORT.md).
    They arrive with the first business milestone (M0.5) together with the
    initial Alembic migration.
    """
