"""Declarative base for SQLAlchemy 2.x ORM models."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class for all mapped models.

    Domain models (orders, menu items, profiles, ...) are defined in a later
    milestone (M0.4) per docs/M0.2_API_AND_DATABASE_DESIGN.md.
    """
