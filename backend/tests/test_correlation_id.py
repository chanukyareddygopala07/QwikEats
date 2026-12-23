"""Tests for the correlation-id request/response header behaviour (M0.5 §3.2)."""

import uuid

from fastapi.testclient import TestClient

from app.main import app, create_app

client = TestClient(app)


def test_response_carries_generated_correlation_id() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    uuid.UUID(response.headers["X-Correlation-ID"])  # valid UUID


def test_valid_inbound_correlation_id_is_echoed() -> None:
    response = client.get("/health", headers={"X-Correlation-ID": "trace-abc.123"})
    assert response.headers["X-Correlation-ID"] == "trace-abc.123"


def test_invalid_inbound_correlation_id_is_replaced() -> None:
    sent = "not a valid id!"
    response = client.get("/health", headers={"X-Correlation-ID": sent})
    value = response.headers["X-Correlation-ID"]
    assert value != sent
    uuid.UUID(value)


def test_overlong_inbound_correlation_id_is_replaced() -> None:
    sent = "a" * 65
    response = client.get("/health", headers={"X-Correlation-ID": sent})
    value = response.headers["X-Correlation-ID"]
    assert value != sent
    uuid.UUID(value)


def test_correlation_id_present_on_not_found() -> None:
    response = client.get("/definitely-not-a-route")
    assert response.status_code == 404
    uuid.UUID(response.headers["X-Correlation-ID"])


def test_correlation_id_present_on_method_not_allowed() -> None:
    response = client.post("/health")
    assert response.status_code == 405
    uuid.UUID(response.headers["X-Correlation-ID"])


def test_correlation_id_present_on_unhandled_exception_response() -> None:
    """The 500 handler runs outside the logging middleware and must add it itself."""
    test_app = create_app()

    @test_app.get("/_boom")
    def boom() -> None:
        raise ValueError("boom")

    response = TestClient(test_app, raise_server_exceptions=False).get("/_boom")
    assert response.status_code == 500
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "INTERNAL_ERROR"
    uuid.UUID(response.headers["X-Correlation-ID"])


def test_health_payload_stays_bare() -> None:
    """Health endpoints keep their ops-convention payload (no envelope)."""
    body = client.get("/health").json()
    assert set(body) == {"status", "service", "version"}
