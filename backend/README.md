# QwikEats Backend (FastAPI)

M0.3 repository foundation + M0.4 Supabase infrastructure: health endpoints,
configuration, an async SQLAlchemy engine with pooling/SSL for Supabase
PostgreSQL, Alembic (async-capable) migrations, and the Supabase JWT/JWKS
verification layer with authentication dependencies. No domain tables,
business endpoints or login/OTP flows exist yet (those belong to M0.5+).

## Stack

* Python 3.13+
* FastAPI (latest stable 0.x line)
* Pydantic v2 (settings and request/response validation)
* SQLAlchemy 2.x (async engine + async sessions via `async_sessionmaker`)
* Alembic (migrations; async engine for `postgresql+asyncpg://` URLs)
* uvicorn (ASGI server)
* structlog (structured logging)
* asyncpg (async PostgreSQL driver, selected via the `DATABASE_URL` scheme)
* PyJWT + cryptography (Supabase JWT verification against JWKS)
* httpx2 (JWKS HTTP client)
* Ruff (lint + format), pytest, pytest-asyncio, aiosqlite (offline DB tests)

## Layout

```text
backend/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI app factory + entry point (lifespan)
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py        # Pydantic Settings (DB pool, Supabase Auth)
│   │   ├── logging.py       # structlog configuration
│   │   ├── supabase_jwt.py  # JWKS client + fail-closed JWT verifier
│   │   └── security.py      # get_current_user + require_role dependencies
│   ├── api/
│   │   └── v1/
│   │       ├── __init__.py
│   │       └── health.py    # /api/v1/health and /api/v1/health/ready
│   ├── db/
│   │   ├── __init__.py
│   │   ├── base.py          # declarative Base (SQLAlchemy 2.x)
│   │   └── session.py       # engine, pooling, SSL, ping_database, get_db
│   └── models/              # domain models (added in M0.5)
├── alembic/
│   ├── env.py               # async migration environment
│   └── versions/            # authoritative schema migration history
├── tests/
│   ├── test_health.py
│   ├── test_config.py
│   ├── test_database.py
│   ├── test_supabase_jwt.py
│   ├── test_security_deps.py
│   └── integration/         # live Supabase tests (-m integration)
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
Never commit `.env` files or real credentials. `backend/.env` is
Git-ignored.

Database (required for `/api/v1/health/ready` and migrations):

* `DATABASE_URL` — Supabase PostgreSQL connection string, pasted exactly as
  provided by Supabase Dashboard -> Connect (direct connection or session-mode
  pooler). Example shape:
  `postgresql+asyncpg://postgres:[password]@db.[project-ref].supabase.co:5432/postgres`
* `DB_POOL_SIZE` (5), `DB_MAX_OVERFLOW` (5), `DB_POOL_TIMEOUT` (30),
  `DB_POOL_PRE_PING` (true) — application-side pool sizing.
* `DB_SSL_MODE` (require) — encrypted connections; `DB_CONNECT_TIMEOUT` (10),
  `DB_PING_TIMEOUT` (5).

Supabase Auth (JWT verification):

* `SUPABASE_URL` — derives the JWKS URL and JWT issuer automatically;
  `SUPABASE_JWKS_URL` / `SUPABASE_JWT_ISSUER` / `SUPABASE_JWT_AUDIENCE`
  (default `authenticated`) can override.
* `JWT_LEEWAY` (60s), `JWKS_CACHE_TTL` (600s), `JWKS_FETCH_TIMEOUT` (5s).
* There is intentionally **no** service-role key setting in M0.4.

Other:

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
* `GET /api/v1/health/ready` — real `SELECT 1` probe; HTTP 200 only when the
  query succeeds, otherwise HTTP 503 with `database` = `not_configured` /
  `unreachable` / `timeout`.
* Automatic OpenAPI documentation: `/docs` (Swagger UI) and `/redoc`.
  The OpenAPI schema is at `/openapi.json`.

Authentication dependencies (`get_current_user`, `require_student`,
`require_staff`, `require_admin`) exist in `app/core/security.py` for future
endpoints; no endpoint uses them yet (M0.5).

## Tests

```bash
uv run pytest -m "not integration"   # unit tests (no credentials needed)
uv run pytest -m integration         # live Supabase tests (skipped without credentials)
```

Unit tests cover settings validation, database URL handling, engine pooling,
session lifecycle, `SELECT 1`/timeout/unreachable/recovery probe behavior,
JWT signature/claim validation, JWKS failure modes and rotation, and the
authentication dependencies. Live tests (skipped when `DATABASE_URL` /
`SUPABASE_URL` are absent) verify the real database, SSL, Alembic
connectivity and the project's JWKS endpoint. No production secrets are
required for the default test run.

## Lint

```bash
uv run ruff check .
uv run ruff format --check .
```

## Alembic

```bash
uv run alembic heads        # inspect migration heads (no database needed)
uv run alembic current      # requires DATABASE_URL
uv run alembic upgrade head # only against an explicitly configured dev database
```

Migrations read the database URL from the `DATABASE_URL` environment
variable; no default URL exists. `backend/alembic/versions/` is the single
authoritative migration history (including future RLS policies) — the
project does not use `supabase/migrations/`.
