"""Async database engine, pooling and session management.

The engine is created from the ``DATABASE_URL`` environment variable (for
Supabase PostgreSQL this is a ``postgresql+asyncpg://...`` URL). Creating the
engine requires an async driver such as ``asyncpg``; the driver is selected
by the URL scheme.

Connection architecture (M0.4):

* One process-wide engine (never one engine per request).
* Application-side pool sizing via ``DB_POOL_SIZE`` / ``DB_MAX_OVERFLOW`` /
  ``DB_POOL_TIMEOUT``.
* ``pool_pre_ping`` so connections recycled from the pool are validated
  before use (Supabase can drop idle connections).
* Encrypted connections by default: ``DB_SSL_MODE=require`` for asyncpg.
* Graceful startup (engine created in the FastAPI lifespan) and shutdown
  (engine disposed on shutdown).
* Readiness probing via :func:`ping_database`, which runs a real ``SELECT 1``
  and never logs credentials or connection strings.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from typing import Literal

import structlog
from sqlalchemy import text
from sqlalchemy.engine.url import make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings, get_settings

logger = structlog.get_logger(__name__)

engine: AsyncEngine | None = None
session_factory: async_sessionmaker[AsyncSession] | None = None

PingState = Literal["connected", "not_configured", "unreachable", "timeout"]


@dataclass(frozen=True)
class DatabasePing:
    """Result of a real database connectivity probe."""

    ok: bool
    state: PingState
    detail: str | None = None


def normalize_database_url(url: str) -> str:
    """Normalise legacy PostgreSQL schemes to the asyncpg driver.

    ``postgres://`` and ``postgresql://`` (as commonly pasted from PaaS
    dashboards) become ``postgresql+asyncpg://``. Percent-encoded characters
    (e.g. ``%2B`` in a password) are preserved exactly as supplied —
    SQLAlchemy unquotes them when building the driver DSN, so re-encoding
    here would break the URL.
    """
    raw = url.strip()
    if raw.startswith("postgres://"):
        return "postgresql+asyncpg://" + raw[len("postgres://") :]
    if raw.startswith("postgresql://"):
        return "postgresql+asyncpg://" + raw[len("postgresql://") :]
    return raw


def redact_database_url(url: str) -> str:
    """Return a log-safe rendering of a database URL (password hidden)."""
    try:
        return make_url(normalize_database_url(url)).render_as_string(hide_password=True)
    except Exception:  # pragma: no cover - never fail logging on a bad URL
        return "<unparseable database url>"


def build_connect_args(database_url: str, settings: Settings) -> dict[str, object]:
    """Driver-specific connect arguments for asyncpg connections.

    * ``ssl`` — forces encrypted connections (Supabase requires SSL).
    * ``timeout`` — TCP connect timeout in seconds.

    Non-asyncpg drivers (e.g. aiosqlite used by offline unit tests) receive
    no driver-specific arguments.
    """
    try:
        drivername = make_url(normalize_database_url(database_url)).drivername
    except Exception:  # pragma: no cover - invalid URLs fail at engine creation
        return {}
    if drivername != "postgresql+asyncpg":
        return {}
    return {
        "ssl": settings.db_ssl_mode,
        "timeout": settings.db_connect_timeout,
    }


def init_engine(database_url: str | None, settings: Settings | None = None) -> AsyncEngine | None:
    """Create the async engine (and session factory) from ``database_url``.

    When ``database_url`` is ``None`` the engine is disabled (database
    features report "not configured" instead of pretending connectivity).

    The engine is shared for the process lifetime; callers must not create
    engines per request. :func:`dispose_engine` tears it down.
    """
    global engine, session_factory
    if not database_url:
        engine = None
        session_factory = None
        return None

    effective = settings if settings is not None else get_settings()
    url = normalize_database_url(database_url)

    engine = create_async_engine(
        url,
        echo=False,
        pool_pre_ping=effective.db_pool_pre_ping,
        pool_size=effective.db_pool_size,
        max_overflow=effective.db_max_overflow,
        pool_timeout=effective.db_pool_timeout,
        connect_args=build_connect_args(url, effective),
    )
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    logger.info(
        "database engine initialized",
        url=redact_database_url(url),
        pool_size=effective.db_pool_size,
        max_overflow=effective.db_max_overflow,
        pool_timeout=effective.db_pool_timeout,
        pre_ping=effective.db_pool_pre_ping,
        ssl_mode=effective.db_ssl_mode,
    )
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


async def _select_one() -> None:
    """Execute a minimal probe query on the current engine."""
    current = get_engine()
    if current is None:  # pragma: no cover - guarded by ping_database
        raise RuntimeError("database engine is not initialized")
    async with current.connect() as connection:
        await connection.execute(text("SELECT 1"))


async def ping_database(timeout: float | None = None) -> DatabasePing:
    """Run a real ``SELECT 1`` probe against the configured database.

    States:

    * ``connected``      — the query succeeded (this is the only state that
                           maps to an HTTP 200 readiness response).
    * ``not_configured`` — no ``DATABASE_URL``/engine.
    * ``timeout``        — the probe exceeded ``timeout``
                           (``DB_PING_TIMEOUT`` by default).
    * ``unreachable``    — connection failed for any other reason.

    The probe detail only ever contains an exception class name, never a
    message that could embed a connection string or password.
    """
    current = get_engine()
    if current is None:
        return DatabasePing(
            ok=False, state="not_configured", detail="DATABASE_URL is not configured"
        )

    effective_timeout = timeout if timeout is not None else get_settings().db_ping_timeout
    try:
        await asyncio.wait_for(_select_one(), effective_timeout)
    except TimeoutError:
        logger.warning("database ping timed out", timeout_seconds=effective_timeout)
        return DatabasePing(
            ok=False,
            state="timeout",
            detail=f"database check timed out after {effective_timeout}s",
        )
    except Exception as exc:  # noqa: BLE001 - any driver error means unreachable
        logger.warning("database ping failed", error_type=type(exc).__name__)
        return DatabasePing(
            ok=False, state="unreachable", detail="database connectivity check failed"
        )
    return DatabasePing(ok=True, state="connected")


async def check_database_connection() -> bool:
    """Return ``True`` when the configured engine can execute ``SELECT 1``."""
    return (await ping_database()).ok
