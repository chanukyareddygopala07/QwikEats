"""Database engine, pooling, session and readiness-probe tests.

Offline tests: connectivity uses a local SQLite (aiosqlite) engine or an
unroutable/closed PostgreSQL port — no Supabase credentials are required.
Live Supabase tests live in ``tests/integration/`` (``-m integration``).
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.pool import QueuePool

from app.core.config import Settings
from app.db import session as db_session
from app.db.session import (
    build_connect_args,
    dispose_engine,
    get_db,
    get_engine,
    init_engine,
    normalize_database_url,
    ping_database,
    redact_database_url,
)

POSTGRES_URL = "postgresql+asyncpg://qwikeats:super-secret-pw@db.example.supabase.co:5432/postgres"


@pytest.fixture(autouse=True)
async def _clean_engine():
    """Ensure every test starts and ends with no engine configured."""
    await dispose_engine()
    yield
    await dispose_engine()


@pytest.fixture
def sqlite_url(tmp_path: Path) -> str:
    return f"sqlite+aiosqlite:///{tmp_path / 'test.db'}"


# --- URL handling -----------------------------------------------------------
def test_normalize_legacy_postgres_scheme() -> None:
    assert normalize_database_url("postgres://user:pw@host/db").startswith("postgresql+asyncpg://")
    assert normalize_database_url("postgresql://user:pw@host/db").startswith(
        "postgresql+asyncpg://"
    )
    assert normalize_database_url(POSTGRES_URL) == POSTGRES_URL


def test_normalize_preserves_url_encoding() -> None:
    """Percent-encoded password characters must not be re-encoded or decoded."""
    encoded = "postgresql://user:p%40ss%2Bword@host:5432/db"
    normalized = normalize_database_url(encoded)
    assert normalized == "postgresql+asyncpg://user:p%40ss%2Bword@host:5432/db"
    assert "%25" not in normalized  # no double encoding


def test_redact_database_url_hides_password() -> None:
    redacted = redact_database_url(POSTGRES_URL)
    assert "super-secret-pw" not in redacted
    assert "***" in redacted
    assert "db.example.supabase.co" in redacted  # host stays visible for ops


def test_build_connect_args_for_asyncpg() -> None:
    settings = Settings(_env_file=None)
    args = build_connect_args(POSTGRES_URL, settings)
    assert args["ssl"] == "require"
    assert args["timeout"] == settings.db_connect_timeout


def test_build_connect_args_skips_non_asyncpg_drivers(sqlite_url: str) -> None:
    assert build_connect_args(sqlite_url, Settings(_env_file=None)) == {}


# --- engine / pool configuration --------------------------------------------
async def test_engine_uses_configured_pool_settings(sqlite_url: str) -> None:
    settings = Settings(
        _env_file=None,
        db_pool_size=7,
        db_max_overflow=3,
        db_pool_timeout=15,
        db_pool_pre_ping=True,
    )
    engine = init_engine(sqlite_url, settings)
    assert engine is not None
    assert isinstance(engine.pool, QueuePool)
    assert engine.pool.size() == 7
    assert engine.pool._max_overflow == 3
    assert engine.pool._pre_ping is True


async def test_engine_defaults_are_application_sized(sqlite_url: str) -> None:
    engine = init_engine(sqlite_url, Settings(_env_file=None))
    assert engine is not None
    assert engine.pool.size() == 5
    assert engine.pool._max_overflow == 5


async def test_single_shared_engine_not_per_request(sqlite_url: str) -> None:
    first = init_engine(sqlite_url, Settings(_env_file=None))
    second = init_engine(sqlite_url, Settings(_env_file=None))  # re-init replaces, not stacks
    assert first is not None and second is not None
    await dispose_engine()
    assert get_engine() is None


def test_init_engine_without_url_disables_engine() -> None:
    assert init_engine(None) is None
    assert get_engine() is None


# --- session lifecycle + SELECT 1 -------------------------------------------
async def test_select_one_connectivity(sqlite_url: str) -> None:
    init_engine(sqlite_url, Settings(_env_file=None))
    ping = await ping_database()
    assert ping.ok is True
    assert ping.state == "connected"


async def test_get_db_yields_working_session(sqlite_url: str) -> None:
    init_engine(sqlite_url, Settings(_env_file=None))
    async for session in get_db():
        result = await session.execute(text("SELECT 1"))
        assert result.scalar() == 1


async def test_get_db_without_engine_raises() -> None:
    with pytest.raises(RuntimeError, match="not configured"):
        async for _ in get_db():  # pragma: no cover - must raise before yielding
            pytest.fail("get_db must not yield when the database is not configured")


async def test_ping_without_configuration() -> None:
    ping = await ping_database()
    assert ping.ok is False
    assert ping.state == "not_configured"


# --- failure modes ----------------------------------------------------------
async def test_unreachable_database_reports_unreachable() -> None:
    # Port 1 on localhost: connection is refused immediately.
    url = "postgresql+asyncpg://qwikeats:super-secret-pw@127.0.0.1:1/postgres"
    settings = Settings(_env_file=None, db_connect_timeout=2.0, db_ping_timeout=5.0)
    init_engine(url, settings)

    ping = await ping_database()

    assert ping.ok is False
    assert ping.state == "unreachable"
    assert ping.detail is not None
    assert "super-secret-pw" not in ping.detail


async def test_connection_timeout_reports_timeout(sqlite_url: str, monkeypatch) -> None:
    init_engine(sqlite_url, Settings(_env_file=None))

    async def slow_probe() -> None:
        await asyncio.sleep(5)

    monkeypatch.setattr(db_session, "_select_one", slow_probe)

    ping = await ping_database(timeout=0.05)

    assert ping.ok is False
    assert ping.state == "timeout"
    assert "timed out" in (ping.detail or "")


async def test_recovery_after_reinitialization(tmp_path: Path) -> None:
    # 1. Database unreachable.
    bad_url = "postgresql+asyncpg://qwikeats:pw@127.0.0.1:1/postgres"
    init_engine(bad_url, Settings(_env_file=None, db_connect_timeout=2.0))
    first = await ping_database()
    assert first.state == "unreachable"

    # 2. Configuration fixed (engine re-initialized) -> probe succeeds.
    good_url = f"sqlite+aiosqlite:///{tmp_path / 'recovery.db'}"
    init_engine(good_url, Settings(_env_file=None))
    second = await ping_database()
    assert second.ok is True
    assert second.state == "connected"
