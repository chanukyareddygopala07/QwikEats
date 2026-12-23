"""Pydantic request/response contracts shared across API versions.

Domain-specific schemas (menu, orders, payments, ...) are added per phase;
``common`` holds the envelope, pagination and error shapes defined by
``docs/M0.2_API_AND_DATABASE_DESIGN.md`` §1.2/§1.6.
"""

from app.schemas.common import (
    ApiSuccess,
    ErrorDetail,
    ErrorResponse,
    Pagination,
    success_payload,
)

__all__ = [
    "ApiSuccess",
    "ErrorDetail",
    "ErrorResponse",
    "Pagination",
    "success_payload",
]
