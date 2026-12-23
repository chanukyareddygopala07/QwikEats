"""Shared response-envelope and pagination contract models.

Implements the conventions frozen in ``docs/M0.5_BACKEND_IMPLEMENTATION_PLAN.md``
§3.2, matching ``docs/M0.2_API_AND_DATABASE_DESIGN.md`` §1.2/§1.6:

* success: ``{"success": true, "data": ...}`` (lists add a sibling
  ``pagination`` block);
* failure: ``{"success": false, "error": {"code", "message}}`` — rendered by
  the framework handlers in ``app.main`` and by ``app.core.errors``;
* ``/health*`` endpoints stay bare payloads by design (ops convention).
"""

from __future__ import annotations

import math
from typing import Any, Literal

from pydantic import BaseModel, Field


class Pagination(BaseModel):
    """Pagination block returned alongside list payloads.

    ``last_page`` is derived server-side so clients never recompute it:
    ``max(1, ceil(total / per_page))`` — an empty list still has page 1.
    """

    total: int = Field(ge=0, description="Total number of matching records")
    page: int = Field(ge=1, description="Current page (1-based)")
    per_page: int = Field(ge=1, description="Page size (1-100; enforced by query deps)")
    last_page: int = Field(ge=1, description="Total number of pages (minimum 1)")

    @classmethod
    def build(cls, total: int, page: int, per_page: int) -> Pagination:
        """Build a validated pagination block, deriving ``last_page``."""
        instance = cls(total=total, page=page, per_page=per_page, last_page=1)
        instance.last_page = max(1, math.ceil(total / per_page))
        return instance


class ErrorDetail(BaseModel):
    """The ``error`` block of the failure envelope."""

    code: str = Field(description="Stable machine-readable error code")
    message: str = Field(
        description="Human-readable message; never contains tokens, secrets or internals"
    )


class ErrorResponse(BaseModel):
    """Failure envelope: ``{"success": false, "error": {...}}``."""

    success: Literal[False] = False
    error: ErrorDetail


class ApiSuccess[T](BaseModel):
    """Success envelope: ``{"success": true, "data": ...}``.

    List endpoints add the ``pagination`` block; use
    ``response_model_exclude_none=True`` so it is omitted for single objects.
    """

    success: Literal[True] = True
    data: T
    pagination: Pagination | None = None


def success_payload(data: Any, pagination: Pagination | None = None) -> dict[str, Any]:
    """Build the success envelope as a plain dict.

    ``pagination`` is included only when provided (list responses).
    """
    payload: dict[str, Any] = {"success": True, "data": data}
    if pagination is not None:
        payload["pagination"] = pagination.model_dump()
    return payload
