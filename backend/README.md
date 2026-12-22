# QwikEats Backend (FastAPI)

M0.3 repository foundation for the QwikEats backend. This milestone contains
scaffolding only: health endpoints, configuration, an async SQLAlchemy engine
setup (Supabase PostgreSQL) and the Alembic foundation. No domain tables,
business endpoints or authentication flows are implemented yet (those belong
to M0.4 and later).

## Stack

* Python 3.13+
* FastAPI (latest stable 0.x line)
* Pydantic v2 (settings and request/response validation)
* SQLAlchemy 2.x (async engine + async sessions via `async_sessionmaker`)
* Alembic (migrations; async endpoint handlers + sync migration scripts)
* uvicorn (ASGI server)
* structlog (structured logging)
* asyncpg (async PostgreSQL driver, selected via the `DATABASE_URL` scheme)
* Ruff (lint + format), pytest, pytest-asyncio, httpx (tests)

## Layout

```text
backend/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI app factory + entry point
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py       # Pydantic Settings
│   │   └── logging.py      # structlog configuration
│   ├── api/
│   │   └── v1/
│   │       ├── __init__.py
│   │       └── health.py   # /api/v1/health and /api/v1/health/ready
│   ├── db/
│   │   ├── __init__.py
│   │   ├── base.py         # declarative Base (SQLAlchemy 2.x)
│   │   └── session.py      # async engine, session factory, get_db dependency
│   └── models/              # domain models (added in M0.4)
├── alembic/
│   ├── env.py
│   └── versions/
├── tests/
│   ├── test_health.py
│   └── test_config.py
├── alembic.ini
├── pyproject.toml
└── .env.example
```

## Requirements

* Python 3.13+
* [uv](https://docs.astral.sh/uv/) (optional; only needed to install from the lockfile)

## Setup

```bash
cd backend
uv sync          # creates .venv and installs from uv.lock (reproducible)
```

`uv.lock` is the committed lockfile; dependencies are installed
reproducibly with `uv sync --locked`.

## Environment

Copy `.env.example` to `.env` (backend/.env) and fill in real values.
Never commit `.env` files or real credentials.

Required (for database features):

* `DATABASE_URL` — Supabase PostgreSQL connection string, e.g.
  `postgresql+asyncpg://postgres:[password]@db.[project-ref].supabase.co:5432/postgres`

Optional:

* `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`,
  `SUPABASE_JWKS_URL` (Supabase Auth integration; service role key is
  backend-only and must never be exposed to mobile apps)
* `CORS_ORIGINS` (comma separated list of allowed origins)
* `LOG_LEVEL` (default `INFO`)

## Running

```bash
uv run uvicorn app.main:app --reload
```

The app listens on `http://127.0.0.1:8000` by default.

## Endpoints

* `GET /health` — service health (no database check).
* `GET /api/v1/health` — versioned health alias.
* `GET /api/v1/health/ready` — database readiness; returns HTTP 503 with
  `status: "unavailable"` when `DATABASE_URL` is not configured or the
  connectivity check fails.
* Automatic OpenAPI documentation: `/docs` (Swagger UI) and `/redoc`.
  The OpenAPI schema is at `/openapi.json`.

## Tests

```bash
uv run pytest
```

Tests cover the health endpoints (with and without a configured database)
and the settings/engine initialization. No production secrets are required.

## Lint

```bash
uv run ruff check .
uv run ruff format --check .
```

## Alembic

```bash
uv run alembic heads        # verify the configuration loads
```

Migrations read the database URL from the `DATABASE_URL` environment
variable. No migration files exist in M0.3.
