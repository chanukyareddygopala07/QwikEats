"""Tests for application settings and database engine initialization."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.db import session as db_session

ENV_KEYS = (
    "APP_ENV",
    "APP_NAME",
    "APP_VERSION",
    "CORS_ORIGINS",
    "DATABASE_URL",
    "SUPABASE_URL",
    "SUPABASE_ANON_KEY",
    "SUPABASE_JWKS_URL",
    "SUPABASE_JWT_ISSUER",
    "SUPABASE_JWT_AUDIENCE",
    "DB_POOL_SIZE",
    "DB_MAX_OVERFLOW",
    "DB_POOL_TIMEOUT",
    "DB_POOL_PRE_PING",
    "DB_SSL_MODE",
    "LOG_LEVEL",
)


@pytest.fixture(autouse=True)
def _isolate_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Drop ambient env vars and .env so settings tests are deterministic."""
    for key in ENV_KEYS:
        monkeypatch.delenv(key, raising=False)


def test_default_settings() -> None:
    settings = Settings(_env_file=None)
    assert settings.app_name == "QwikEats"
    assert settings.app_version == "0.1.0"
    assert settings.app_env == "development"
    assert settings.database_url is None
    assert settings.cors_origins == ""


def test_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_NAME", "QwikEats-Test")
    settings = Settings(_env_file=None)
    assert settings.app_name == "QwikEats-Test"


def test_cors_origins_comma_separated() -> None:
    settings = Settings(
        _env_file=None, cors_origins="http://localhost:3000, https://qwikeats.example"
    )
    assert settings.cors_origin_list == ["http://localhost:3000", "https://qwikeats.example"]


def test_pool_settings_defaults() -> None:
    settings = Settings(_env_file=None)
    assert settings.db_pool_size == 5
    assert settings.db_max_overflow == 5
    assert settings.db_pool_timeout == 30
    assert settings.db_pool_pre_ping is True
    assert settings.db_ssl_mode == "require"
    assert settings.db_connect_timeout == 10.0
    assert settings.db_ping_timeout == 5.0


def test_pool_settings_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DB_POOL_SIZE", "12")
    monkeypatch.setenv("DB_MAX_OVERFLOW", "4")
    monkeypatch.setenv("DB_POOL_TIMEOUT", "45")
    settings = Settings(_env_file=None)
    assert settings.db_pool_size == 12
    assert settings.db_max_overflow == 4
    assert settings.db_pool_timeout == 45


def test_service_role_key_is_not_a_setting() -> None:
    """M0.4 must not introduce the Supabase service-role key."""
    assert "supabase_service_role_key" not in Settings.model_fields


def test_database_url_scheme_validated() -> None:
    with pytest.raises(ValidationError, match="not supported"):
        Settings(_env_file=None, database_url="mysql://user:pw@host/db")
    assert Settings(_env_file=None, database_url=POSTGRES_URL).database_url == POSTGRES_URL


def test_ssl_mode_validated() -> None:
    with pytest.raises(ValidationError, match="DB_SSL_MODE"):
        Settings(_env_file=None, db_ssl_mode="maybe")
    assert Settings(_env_file=None, db_ssl_mode="VERIFY-FULL").db_ssl_mode == "verify-full"


def test_jwt_settings_defaults() -> None:
    settings = Settings(_env_file=None)
    assert settings.supabase_jwt_audience == "authenticated"
    assert settings.jwt_leeway == 60
    assert settings.jwks_cache_ttl == 600
    assert settings.jwks_fetch_timeout == 5.0
    assert settings.auth_configured is False
    assert settings.jwks_endpoint is None
    assert settings.jwt_issuer is None


def test_jwks_and_issuer_derived_from_supabase_url() -> None:
    settings = Settings(_env_file=None, supabase_url="https://abcdefgh.supabase.co/")
    assert settings.jwks_endpoint == ("https://abcdefgh.supabase.co/auth/v1/.well-known/jwks.json")
    assert settings.jwt_issuer == "https://abcdefgh.supabase.co/auth/v1"
    assert settings.auth_configured is True


def test_explicit_jwks_and_issuer_override_derived_values() -> None:
    settings = Settings(
        _env_file=None,
        supabase_url="https://abcdefgh.supabase.co",
        supabase_jwks_url="https://custom.example/jwks.json/",
        supabase_jwt_issuer="https://custom.example/issuer/",
    )
    assert settings.jwks_endpoint == "https://custom.example/jwks.json"
    assert settings.jwt_issuer == "https://custom.example/issuer"


async def test_init_engine_creates_engine_from_settings() -> None:
    url = "postgresql+asyncpg://qwikeats:secret@localhost:5432/qwikeats"
    engine = db_session.init_engine(url, Settings(_env_file=None, db_connect_timeout=1.0))
    assert engine is not None
    assert db_session.get_engine() is engine
    await db_session.dispose_engine()
    assert db_session.get_engine() is None


def test_init_engine_without_url_disables_engine() -> None:
    assert db_session.init_engine(None) is None
    assert db_session.get_engine() is None


POSTGRES_URL = "postgresql+asyncpg://qwikeats:secret@db.example.supabase.co:5432/postgres"
