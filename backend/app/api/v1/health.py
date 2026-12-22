"""Versioned health endpoints.

These routes are mounted under the ``/api/v1`` prefix (see ``app.main``).
"""

from typing import Any

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.core.config import get_settings
from app.db.session import check_database_connection, get_engine

router = APIRouter(prefix="/api/v1", tags=["health"])


class HealthResponse(BaseModel):
    """Response body for the health endpoints."""

    status: str
    service: str
    version: str


def health_payload() -> HealthResponse:
    """Build the standard health payload (service and version only)."""
    settings = get_settings()
    return HealthResponse(
        status="healthy",
        service="qwikeats-api",
        version=settings.app_version,
    )


def readiness_payload(status: str, database: str, detail: str | None = None) -> dict[str, Any]:
    """Build the readiness response body."""
    payload: dict[str, Any] = {"status": status, "database": database}
    if detail is not None:
        payload["detail"] = detail
    return payload


@router.get("/health", response_model=HealthResponse)
def get_health() -> HealthResponse:
    """Health of the service (does not check the database)."""
    return health_payload()


@router.get("/health/ready")
async def get_ready() -> JSONResponse:
    """Check database connectivity when ``DATABASE_URL`` is configured.

    When the database is not configured, or the connectivity check fails,
    the endpoint reports an honest "unavailable" response with HTTP 503.
    """
    if get_engine() is None:
        return JSONResponse(
            status_code=503,
            content=readiness_payload(
                status="unavailable",
                database="not_configured",
                detail="DATABASE_URL is not configured",
            ),
        )
    if not await check_database_connection():
        return JSONResponse(
            status_code=503,
            content=readiness_payload(
                status="unavailable",
                database="unreachable",
                detail="database connectivity check failed",
            ),
        )
    return JSONResponse(
        status_code=200,
        content=readiness_payload(status="ready", database="connected"),
    )
