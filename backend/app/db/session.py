"""Async database engine and session management.

The engine is created from the ``DATABASE_URL`` environment variable (for
Supabase PostgreSQL this is a ``postgresql+asyncpg://...`` URL). Creating the
engine requires an async driver such as ``asyncpg``; the driver is selected
by the URL scheme.

This module owns the engine lifecycle:

* :func:`init_engine` creates the engine and the ``async_sessionmaker`` when a
  database URL is configured.
* :func:`get_engine` exposes the engine (or ``None`` when not configured).
* :func:`get_db` is the FastAPI dependency that yields a session.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

engine: AsyncEngine | None = None
session_factory: async_sessionmaker[AsyncSession] | None = None


def init_engine(database_url: str | None) -> AsyncEngine | None:
    """Create the async engine (and session factory) from ``database_url``.

    When ``database_url`` is ``None`` the engine is disabled (database
    features report "not configured" instead of pretending connectivity).
    """
    global engine, session_factory
    if not database_url:
        engine = None
        session_factory = None
        return None

    engine = create_async_engine(
        database_url,
        echo=False,
    )
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    return engine


def get_engine() -> AsyncEngine | None:
    """Return the configured async engine, or ``None`` when not configured."""
    return engine


async def dispose_engine() -> None:
    """Dispose the engine and reset the session factory."""
    global engine, session_factory
    if engine is not None:
        await engine.dispose()
    engine = None
    session_factory = None


async def get_db() -> AsyncGenerator[AsyncSession]:
    """FastAPI dependency that yields an async database session."""
    if session_factory is None:
        raise RuntimeError(
            "Database is not configured: set DATABASE_URL to enable database access."
        )
    async with session_factory() as session:
        yield session


async def check_database_connection() -> bool:
    """Return ``True`` when the configured engine can execute a query.

    Returns ``False`` when no engine is configured or the connectivity
    check fails.
    """
    current = get_engine()
    if current is None:
        return False
    try:
        async with current.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except Exception:
        return False
    return True
