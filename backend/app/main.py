"""FastAPI application entry point for the QwikEats backend."""

from __future__ import annotations

import re
import time
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

import structlog
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.api.v1.health import HealthResponse, health_payload
from app.api.v1.health import router as v1_health_router
from app.core import supabase_jwt
from app.core.config import get_settings
from app.core.errors import AppError, app_error_handler
from app.core.logging import configure_logging
from app.db import session as db_session

logger = structlog.get_logger(__name__)

#: Accepted inbound correlation ids: short, printable, header-safe tokens.
#: Anything else (missing, malformed, overlong) is replaced with a fresh UUID
#: so untrusted input is never reflected verbatim to the client.
CORRELATION_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")

#: OpenAPI tag catalog (one tag per API domain; see M0.5 plan §3.2).
OPENAPI_TAGS: list[dict[str, str]] = [
    {"name": "health", "description": "Liveness and readiness probes (bare payloads by design)."},
    {
        "name": "auth",
        "description": (
            "Current-user endpoint. Clients sign in directly with Supabase Auth (D-3); "
            "this API only verifies Supabase JWTs and authorizes via app_metadata.role."
        ),
    },
    {
        "name": "menu",
        "description": (
            "Categories, menu items and customizations (reads public; writes staff/admin)."
        ),
    },
    {
        "name": "cart",
        "description": "Stateless cart validation with server-side pricing (D-4).",
    },
    {
        "name": "orders",
        "description": "Order creation, lookup, status polling and state transitions.",
    },
    {
        "name": "payments",
        "description": (
            "Razorpay order creation, webhook, status and refunds (server-side verification)."
        ),
    },
    {"name": "staff", "description": "Canteen staff operations: feed, availability, schedule."},
    {
        "name": "admin",
        "description": "Administrator operations: orders, sales, users, configuration, audit logs.",
    },
    {"name": "notifications", "description": "Device push-token registration."},
]


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Log every request with a correlation id and echo it on the response.

    A valid inbound ``X-Correlation-ID`` header is reused for cross-service
    tracing; anything else is replaced with a fresh UUID.
    """

    async def dispatch(self, request: Request, call_next: Any) -> Any:
        inbound = request.headers.get("X-Correlation-ID", "")
        correlation_id = inbound if CORRELATION_ID_PATTERN.match(inbound) else str(uuid.uuid4())
        request.state.correlation_id = correlation_id
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            logger.exception(
                "request failed",
                correlation_id=correlation_id,
                method=request.method,
                path=request.url.path,
            )
            raise
        duration_ms = (time.perf_counter() - start) * 1000
        logger.info(
            "request completed",
            correlation_id=correlation_id,
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            duration_ms=round(duration_ms, 2),
        )
        response.headers["X-Correlation-ID"] = correlation_id
        return response


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Initialize the database engine from settings and dispose it on shutdown.

    Startup is deliberately passive: no database connection is attempted and
    no success is reported here. Readiness is only ever established by the
    real probe behind ``GET /api/v1/health/ready``.
    """
    settings = get_settings()
    db_session.init_engine(settings.database_url)
    logger.info(
        "startup complete",
        database_configured=bool(settings.database_url),
        auth_configured=settings.auth_configured,
        app_env=settings.app_env,
    )
    yield
    await db_session.dispose_engine()
    await supabase_jwt.aclose_verifier()


def _build_openapi(app: FastAPI) -> dict[str, Any]:
    """Build the OpenAPI schema with the tag catalog and security scheme.

    The ``HTTPBearer`` scheme is registered up front so secured operations can
    reference it from their first implementation (Phase 2+); no operation
    requires it yet, so the current spec stays fully public.
    """
    if app.openapi_schema is not None:
        return app.openapi_schema
    schema = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        routes=app.routes,
        tags=OPENAPI_TAGS,
    )
    schema.setdefault("components", {}).setdefault("securitySchemes", {})["HTTPBearer"] = {
        "type": "http",
        "scheme": "bearer",
        "description": (
            "Supabase JWT (RS256/ES256). Roles come exclusively from the verified "
            "app_metadata.role claim."
        ),
    }
    app.openapi_schema = schema
    return schema


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    configure_logging()
    settings = get_settings()

    app = FastAPI(
        title=f"{settings.app_name} API",
        version=settings.app_version,
        lifespan=lifespan,
        description=(
            "QwikEats backend — FastAPI + Supabase. "
            'Success responses: `{"success": true, "data": ...}` (lists add a sibling '
            '`pagination` block); failures: `{"success": false, "error": {"code", "message}}`. '
            "Authentication: Supabase JWT via `Authorization: Bearer` "
            "(see the HTTPBearer security scheme); roles come only from app_metadata.role."
        ),
    )

    # CORS: only the origins configured via CORS_ORIGINS are allowed.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(RequestLoggingMiddleware)

    # Versioned API (all versioned endpoints live under /api/v1).
    app.include_router(v1_health_router)

    @app.get("/health", response_model=HealthResponse, tags=["health"])
    def health_root() -> HealthResponse:
        """Unversioned health endpoint (M0.3 requirement)."""
        return health_payload()

    # Business errors (app.core.errors) render the standard failure envelope.
    app.add_exception_handler(AppError, app_error_handler)

    def openapi() -> dict[str, Any]:
        """OpenAPI schema with tag catalog + HTTPBearer scheme (cached)."""
        return _build_openapi(app)

    app.openapi = openapi  # type: ignore[method-assign]

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "success": False,
                "error": {
                    "code": f"HTTP_{exc.status_code}",
                    "message": str(exc.detail),
                },
            },
        )

    @app.exception_handler(RequestValidationError)
    async def request_validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        first_error = exc.errors()[0]
        message = first_error.get("msg", "Invalid request")
        return JSONResponse(
            status_code=422,
            content={"success": False, "error": {"code": "VALIDATION_ERROR", "message": message}},
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.error("unhandled exception", exc_info=exc)
        # ServerErrorMiddleware sits outside the request-logging middleware, so
        # this response must attach the correlation id itself (read from the
        # shared ASGI scope set by RequestLoggingMiddleware).
        correlation_id = getattr(request.state, "correlation_id", None)
        headers = {"X-Correlation-ID": correlation_id} if isinstance(correlation_id, str) else None
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "error": {"code": "INTERNAL_ERROR", "message": "Internal server error"},
            },
            headers=headers,
        )

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
