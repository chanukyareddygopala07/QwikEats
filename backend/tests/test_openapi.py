"""Tests for the OpenAPI document metadata (tag catalog + security scheme)."""

from fastapi.testclient import TestClient

from app.main import OPENAPI_TAGS, app

client = TestClient(app)

EXPECTED_TAG_NAMES = {
    "health",
    "auth",
    "menu",
    "cart",
    "orders",
    "payments",
    "staff",
    "admin",
    "notifications",
}


def test_openapi_includes_http_bearer_security_scheme() -> None:
    schema = client.get("/openapi.json").json()
    scheme = schema["components"]["securitySchemes"]["HTTPBearer"]
    assert scheme["type"] == "http"
    assert scheme["scheme"] == "bearer"
    assert "app_metadata.role" in scheme["description"]


def test_openapi_declares_all_domain_tags() -> None:
    schema = client.get("/openapi.json").json()
    declared = {tag["name"] for tag in schema.get("tags", [])}
    assert {tag["name"] for tag in OPENAPI_TAGS} == EXPECTED_TAG_NAMES
    assert declared >= EXPECTED_TAG_NAMES


def test_health_operations_are_tagged_and_public() -> None:
    schema = client.get("/openapi.json").json()
    for path in ("/health", "/api/v1/health", "/api/v1/health/ready"):
        operation = next(iter(schema["paths"][path].values()))
        assert "health" in operation.get("tags", [])
        assert "security" not in operation


def test_openapi_has_no_global_security_requirement() -> None:
    """Nothing requires auth globally yet — health and the spec stay public."""
    schema = client.get("/openapi.json").json()
    assert "security" not in schema


def test_health_ready_documents_200_and_503_responses() -> None:
    """GET /api/v1/health/ready must document both outcomes with schemas (M0.5 §3.2)."""
    schema = client.get("/openapi.json").json()
    operation = schema["paths"]["/api/v1/health/ready"]["get"]
    for status in ("200", "503"):
        assert status in operation["responses"], f"missing documented {status}"
        ref = operation["responses"][status]["content"]["application/json"]["schema"]["$ref"]
        assert ref.startswith("#/components/schemas/")
        component = schema["components"]["schemas"][ref.rsplit("/", 1)[-1]]
        assert set(component["properties"]) >= {"status", "database"}
    assert "not_configured" in operation["responses"]["503"]["description"]
    assert "unreachable" in operation["responses"]["503"]["description"]
    assert "timeout" in operation["responses"]["503"]["description"]


def test_openapi_info_matches_settings() -> None:
    schema = client.get("/openapi.json").json()
    assert schema["info"]["title"] == "QwikEats API"
    assert schema["info"]["version"] == "0.1.0"
    assert "success" in schema["info"]["description"]
