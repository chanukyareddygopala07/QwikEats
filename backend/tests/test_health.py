"""Tests for the health endpoints."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root_health() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "service": "qwikeats-api",
        "version": "0.1.0",
    }


def test_versioned_health() -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "healthy"
    assert body["service"] == "qwikeats-api"
    assert body["version"] == "0.1.0"


def test_versioned_health_ready_reports_not_configured(monkeypatch) -> None:
    import app.api.v1.health as health_module

    monkeypatch.setattr(health_module, "get_engine", lambda: None)

    response = client.get("/api/v1/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "unavailable"
    assert body["database"] == "not_configured"


def test_versioned_health_ready_reports_unreachable(monkeypatch) -> None:
    import app.api.v1.health as health_module

    async def fake_check() -> bool:
        return False

    monkeypatch.setattr(health_module, "get_engine", lambda: object())
    monkeypatch.setattr(health_module, "check_database_connection", fake_check)

    response = client.get("/api/v1/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "unavailable"
    assert body["database"] == "unreachable"


def test_versioned_health_ready_reports_ready(monkeypatch) -> None:
    import app.api.v1.health as health_module

    async def fake_check() -> bool:
        return True

    monkeypatch.setattr(health_module, "get_engine", lambda: object())
    monkeypatch.setattr(health_module, "check_database_connection", fake_check)

    response = client.get("/api/v1/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["database"] == "connected"


def test_openapi_documentation_available() -> None:
    response = client.get("/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]
    assert "/health" in paths
    assert "/api/v1/health" in paths
    assert "/api/v1/health/ready" in paths


def test_swagger_ui_available() -> None:
    response = client.get("/docs")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]


def test_redoc_available() -> None:
    response = client.get("/redoc")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]


def test_http_exception_uses_error_envelope() -> None:
    from fastapi import HTTPException
    from fastapi.testclient import TestClient as TC

    from app.main import create_app

    test_app = create_app()

    @test_app.get("/_test/boom")
    def boom() -> None:
        raise HTTPException(status_code=404, detail="not found")

    client = TC(test_app)
    response = client.get("/_test/boom")
    assert response.status_code == 404
    assert response.json() == {
        "success": False,
        "error": {"code": "HTTP_404", "message": "not found"},
    }


def test_request_validation_error_uses_error_envelope() -> None:
    from fastapi.testclient import TestClient as TC
    from pydantic import BaseModel

    from app.main import create_app

    class Item(BaseModel):
        name: str

    test_app = create_app()

    @test_app.post("/_test/item")
    def create_item(item: Item) -> Item:
        return item

    client = TC(test_app)
    response = client.post("/_test/item", json={"wrong": 1})
    assert response.status_code == 422
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert isinstance(body["error"]["message"], str)
    assert body["error"]["message"]
