"""Tests for application settings and database engine initialization."""

from app.core.config import Settings
from app.db import session as db_session


def test_default_settings() -> None:
    settings = Settings()
    assert settings.app_name == "QwikEats"
    assert settings.app_version == "0.1.0"
    assert settings.app_env == "development"
    assert settings.database_url is None
    assert settings.cors_origins == ""


def test_env_override(monkeypatch) -> None:
    monkeypatch.setenv("APP_NAME", "QwikEats-Test")
    settings = Settings()
    assert settings.app_name == "QwikEats-Test"


def test_cors_origins_comma_separated(monkeypatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:3000, https://qwikeats.example")
    settings = Settings()
    assert settings.cors_origins == "http://localhost:3000, https://qwikeats.example"
    assert settings.cors_origin_list == ["http://localhost:3000", "https://qwikeats.example"]


async def test_init_engine_creates_engine_from_settings() -> None:
    url = "postgresql+asyncpg://qwikeats:secret@localhost:5432/qwikeats"
    engine = db_session.init_engine(url)
    assert engine is not None
    assert db_session.get_engine() is engine
    await db_session.dispose_engine()
    assert db_session.get_engine() is None


def test_init_engine_without_url_disables_engine() -> None:
    assert db_session.init_engine(None) is None
    assert db_session.get_engine() is None
