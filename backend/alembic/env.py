"""Alembic migration environment.

Database URL handling:

* The URL comes from the ``DATABASE_URL`` environment variable (or the
  ``sqlalchemy.url`` ini setting as a fallback). No URL is hardcoded and no
  default production URL exists.
* Legacy ``postgres://`` / ``postgresql://`` schemes are normalised to
  ``postgresql+asyncpg://`` by :func:`app.db.session.normalize_database_url`.

Async support (per docs/M0.2_API_AND_DATABASE_DESIGN.md §2.2.16):

* ``postgresql+asyncpg://`` URLs run migrations through an async engine with
  ``asyncio.run()`` and ``connection.run_sync(...)``.
* Sync driver URLs keep the classic ``engine_from_config`` path.

Authoritative migration workflow (M0.4 decision):

* ``backend/alembic/versions/`` is the **single** schema-migration history
  for QwikEats, including future RLS policies. ``supabase/migrations/`` is
  not used, so there is no duplicate history to reconcile.
"""

import asyncio
import os
from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool
from sqlalchemy.ext.asyncio import create_async_engine

from alembic import context
from app.db.base import Base
from app.db.session import normalize_database_url

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Model metadata used for `alembic revision --autogenerate` comparisons.
# Domain models land in a later milestone (business tables are out of scope
# for M0.4), so this metadata is currently empty by design.
target_metadata = Base.metadata


def get_url() -> str:
    """Return the database URL from DATABASE_URL or the ini setting."""
    url = os.environ.get("DATABASE_URL")
    if not url:
        url = config.get_main_option("sqlalchemy.url")
    if not url:
        raise RuntimeError("No database URL configured: set the DATABASE_URL environment variable.")
    return normalize_database_url(url)


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode (emit SQL without a database)."""
    context.configure(
        url=get_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def _do_run_migrations(connection) -> None:  # noqa: ANN001 - SQLAlchemy API
    """Configure the migration context and run migrations on ``connection``."""
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode against the configured database."""
    url = get_url()

    if url.startswith("postgresql+asyncpg"):
        asyncio.run(_run_async_migrations(url))
        return

    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = url
    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        _do_run_migrations(connection)


async def _run_async_migrations(url: str) -> None:
    """Run migrations using an async engine (asyncpg driver)."""
    connectable = create_async_engine(url, poolclass=pool.NullPool)
    try:
        async with connectable.connect() as connection:
            await connection.run_sync(_do_run_migrations)
    finally:
        await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
