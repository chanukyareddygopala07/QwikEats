"""FastAPI application entry point for the QwikEats backend."""

from __future__ import annotations

import time
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

import structlog
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.api.v1.health import HealthResponse, health_payload
from app.api.v1.health import router as v1_health_router
from app.core import supabase_jwt
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db import session as db_session

logger = structlog.get_logger(__name__)


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Log every request with a correlation id."""

    async def dispatch(self, request: Request, call_next: Any) -> Any:
        correlation_id = str(uuid.uuid4())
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


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    configure_logging()
    settings = get_settings()

    app = FastAPI(
        title=f"{settings.app_name} API",
        version=settings.app_version,
        lifespan=lifespan,
        description="QwikEats backend (M0.4 Supabase infrastructure).",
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

    @app.get("/health", response_model=HealthResponse)
    def health_root() -> HealthResponse:
        """Unversioned health endpoint (M0.3 requirement)."""
        return health_payload()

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
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "error": {"code": "INTERNAL_ERROR", "message": "Internal server error"},
            },
        )

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
