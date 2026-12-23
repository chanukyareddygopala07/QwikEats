"""Tests for the business error registry, AppError and its handler."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.errors import ERROR_REGISTRY, AppError, app_error_handler


def test_registry_matches_plan_section_9() -> None:
    """The registry must stay in sync with M0.5 plan §9 (codes and statuses)."""
    expected = {
        "COLLEGE_MEMBERSHIP_REQUIRED": 403,
        "NOT_FOUND": 404,
        "ORDER_NOT_FOUND": 404,
        "MENU_ITEM_NOT_FOUND": 404,
        "INVALID_ORDER_TRANSITION": 409,
        "ITEM_UNAVAILABLE": 409,
        "IDEMPOTENCY_CONFLICT": 409,
        "DUPLICATE_RESOURCE": 409,
        "CANTEEN_CLOSED": 409,
        "PAYMENT_PROVIDER_ERROR": 502,
        "PAYMENT_SIGNATURE_INVALID": 400,
        "RATE_LIMITED": 429,
    }
    actual = {code: status for code, (status, _message) in ERROR_REGISTRY.items()}
    assert actual == expected


def test_app_error_uses_registered_status_and_default_message() -> None:
    error = AppError("ORDER_NOT_FOUND")
    assert error.status_code == 404
    assert error.message == "Order not found"
    assert str(error) == "Order not found"
    assert error.code == "ORDER_NOT_FOUND"


def test_app_error_accepts_custom_message() -> None:
    error = AppError("ITEM_UNAVAILABLE", "Masala Dosa is sold out")
    assert error.status_code == 409
    assert error.message == "Masala Dosa is sold out"


def test_app_error_rejects_unknown_code() -> None:
    with pytest.raises(ValueError, match="unknown business error code"):
        AppError("TOTALLY_MADE_UP")


def _app_with_boom_route(code: str, message: str | None = None) -> FastAPI:
    app = FastAPI()

    @app.get("/boom")
    def boom() -> None:
        raise AppError(code, message)

    app.add_exception_handler(AppError, app_error_handler)
    return app


def test_app_error_handler_renders_failure_envelope() -> None:
    client = TestClient(
        _app_with_boom_route("INVALID_ORDER_TRANSITION", "Cannot move order from READY to ACCEPTED")
    )
    response = client.get("/boom")
    assert response.status_code == 409
    assert response.json() == {
        "success": False,
        "error": {
            "code": "INVALID_ORDER_TRANSITION",
            "message": "Cannot move order from READY to ACCEPTED",
        },
    }


def test_app_error_handler_uses_default_message_when_no_override() -> None:
    client = TestClient(_app_with_boom_route("RATE_LIMITED"))
    response = client.get("/boom")
    assert response.status_code == 429
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "RATE_LIMITED"


def test_app_error_handler_does_not_leak_internals() -> None:
    client = TestClient(_app_with_boom_route("PAYMENT_PROVIDER_ERROR"))
    response = client.get("/boom")
    assert response.status_code == 502
    message = response.json()["error"]["message"]
    assert "Traceback" not in message
    assert "secret" not in message.lower()
