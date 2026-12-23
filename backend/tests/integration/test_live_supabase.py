"""Live Supabase integration tests (opt-in).

Run with::

    uv run pytest -m integration

These tests require a configured development Supabase project. They are
skipped automatically (never failed) when ``DATABASE_URL`` / ``SUPABASE_URL``
are absent, so normal CI runs and developer machines without credentials are
unaffected. No credential is ever printed.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic.config import Config as AlembicConfig
from sqlalchemy import text

from alembic import command
from app.core.config import Settings, get_settings
from app.db.session import dispose_engine, init_engine, ping_database

pytestmark = pytest.mark.integration

BACKEND_DIR = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def settings() -> Settings:
    """Settings from backend/.env and the environment (cached app settings)."""
    return get_settings()


def _skip_unless_db(settings: Settings) -> None:
    if not settings.database_url:
        pytest.skip("BLOCKED: DATABASE_URL not configured (live Supabase credentials unavailable)")


def _skip_unless_auth(settings: Settings) -> None:
    if not settings.auth_configured:
        pytest.skip("BLOCKED: SUPABASE_URL / JWKS configuration not available")


async def test_live_select_one(settings: Settings) -> None:
    """Real SELECT 1 against the configured Supabase PostgreSQL."""
    _skip_unless_db(settings)
    init_engine(settings.database_url, settings)
    try:
        ping = await ping_database()
        assert ping.ok is True, f"SELECT 1 failed: {ping.state} ({ping.detail})"
        assert ping.state == "connected"
    finally:
        await dispose_engine()


async def test_live_ssl_connection(settings: Settings) -> None:
    """The connection to Supabase must be encrypted (SSL in use)."""
    _skip_unless_db(settings)
    engine = init_engine(settings.database_url, settings)
    assert engine is not None
    try:
        async with engine.connect() as connection:
            result = await connection.execute(
                text("SELECT ssl FROM pg_stat_ssl WHERE pid = pg_backend_pid()")
            )
            row = result.first()
            assert row is not None, "pg_stat_ssl has no row for this backend"
            assert row[0] is True, "connection to Supabase is not using SSL"
    finally:
        await dispose_engine()


def test_live_alembic_current(settings: Settings) -> None:
    """Alembic can connect to and inspect the configured database."""
    _skip_unless_db(settings)
    cfg = AlembicConfig(str(BACKEND_DIR / "alembic.ini"))
    # Must not raise (an unconfigured/unknown database makes this fail).
    command.current(cfg, verbose=True)


def test_live_jwks_endpoint_reachable(settings: Settings) -> None:
    """The project's JWKS endpoint answers with a JWKS document."""
    _skip_unless_auth(settings)
    import httpx2 as httpx

    jwks_url = settings.jwks_endpoint
    assert jwks_url is not None
    with httpx.Client(timeout=10.0) as client:
        response = client.get(jwks_url)
    assert response.status_code == 200, f"JWKS endpoint returned HTTP {response.status_code}"
    payload = response.json()
    assert isinstance(payload, dict) and isinstance(payload.get("keys"), list)


def test_live_signing_key_compatibility(settings: Settings) -> None:
    """The project must expose asymmetric signing keys usable by verification.

    A project still on the legacy symmetric (HS256) signing key returns an
    empty ``keys`` list; that configuration cannot be verified from FastAPI
    and must be fixed in the Supabase dashboard (generate a signing key).
    """
    _skip_unless_auth(settings)
    import httpx2 as httpx

    from app.core.supabase_jwt import DEFAULT_ALLOWED_ALGORITHMS

    jwks_url = settings.jwks_endpoint
    assert jwks_url is not None
    with httpx.Client(timeout=10.0) as client:
        response = client.get(jwks_url)
    assert response.status_code == 200
    keys = response.json().get("keys", [])

    if not keys:
        pytest.fail(
            "JWKS exposes no keys: the project still uses the legacy symmetric "
            "signing key. Generate a signing key in Supabase Dashboard -> "
            "Authentication -> Sign In / Providers -> Signing Keys."
        )

    algorithms = {key.get("alg") for key in keys if isinstance(key, dict)}
    assert algorithms & set(DEFAULT_ALLOWED_ALGORITHMS), (
        f"no usable signing algorithm in JWKS (found: {sorted(a for a in algorithms if a)}); "
        f"expected one of {DEFAULT_ALLOWED_ALGORITHMS}"
    )
