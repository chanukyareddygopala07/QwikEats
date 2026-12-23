"""Business error registry and application error type (M0.5 plan §9).

Routers and services raise :class:`AppError` with a canonical code; the
registered ``(status, default message)`` renders the standard failure envelope
``{"success": false, "error": {"code", "message}}`` via
:func:`app_error_handler`.

Codes cover **business conditions only** — framework-level failures keep the
pre-existing handlers in ``app.main`` (``HTTP_<status>``, ``VALIDATION_ERROR``,
``INTERNAL_ERROR``). Adding a code to :data:`ERROR_REGISTRY` is the only
sanctioned way to introduce a new business error code.
"""

from __future__ import annotations

import structlog
from fastapi import Request
from fastapi.responses import JSONResponse

logger = structlog.get_logger(__name__)

#: code -> (HTTP status, default message).
ERROR_REGISTRY: dict[str, tuple[int, str]] = {
    "COLLEGE_MEMBERSHIP_REQUIRED": (403, "College membership is required to place orders"),
    "NOT_FOUND": (404, "Resource not found"),
    "ORDER_NOT_FOUND": (404, "Order not found"),
    "MENU_ITEM_NOT_FOUND": (404, "Menu item not found"),
    "INVALID_ORDER_TRANSITION": (409, "The requested order status transition is not allowed"),
    "ITEM_UNAVAILABLE": (409, "One or more items are unavailable"),
    "IDEMPOTENCY_CONFLICT": (409, "Idempotency key was already used with a different request"),
    "DUPLICATE_RESOURCE": (409, "Resource already exists"),
    "CANTEEN_CLOSED": (409, "The canteen is currently closed"),
    "PAYMENT_PROVIDER_ERROR": (502, "Payment provider is unavailable; please retry"),
    "PAYMENT_SIGNATURE_INVALID": (400, "Invalid payment signature"),
    "RATE_LIMITED": (429, "Too many requests; please retry later"),
}


class AppError(Exception):
    """A business error with a canonical code.

    ``code`` must exist in :data:`ERROR_REGISTRY` — an unknown code raises
    ``ValueError`` at construction time so typos fail fast in tests.
    """

    def __init__(self, code: str, message: str | None = None) -> None:
        try:
            status_code, default_message = ERROR_REGISTRY[code]
        except KeyError:
            raise ValueError(f"unknown business error code: {code!r}") from None
        self.code = code
        self.status_code = status_code
        self.message = message or default_message
        super().__init__(self.message)


def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    """Render :class:`AppError` as the standard failure envelope."""
    logger.debug("business error", code=exc.code, status_code=exc.status_code)
    return JSONResponse(
        status_code=exc.status_code,
        content={"success": False, "error": {"code": exc.code, "message": exc.message}},
    )
