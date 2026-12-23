"""Tests for the FastAPI authentication/authorization dependencies.

Covers ``get_current_user`` and the ``require_role`` role interface with
mocked JWKS responses and locally generated keys — no real project or
production token is involved.
"""

from __future__ import annotations

import json
import time
from typing import Any

import httpx2 as httpx
import jwt as pyjwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from jwt.algorithms import RSAAlgorithm

from app.core import security
from app.core.supabase_jwt import SupabaseJWTVerifier

ISSUER = "https://testproject.supabase.co/auth/v1"
AUDIENCE = "authenticated"
JWKS_URL = "https://testproject.supabase.co/auth/v1/.well-known/jwks.json"


@pytest.fixture(scope="module")
def private_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def make_jwk(private_key: rsa.RSAPrivateKey, kid: str = "kid-1") -> dict[str, Any]:
    jwk = json.loads(RSAAlgorithm.to_jwk(private_key.public_key()))
    jwk.update({"kid": kid, "alg": "RS256", "use": "sig"})
    return jwk


def make_token(
    private_key: rsa.RSAPrivateKey,
    *,
    exp_offset: int = 3600,
    app_metadata: dict[str, Any] | None = None,
    user_metadata: dict[str, Any] | None = None,
    extra_claims: dict[str, Any] | None = None,
) -> str:
    now = int(time.time())
    payload: dict[str, Any] = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": "user-uuid-1",
        "iat": now,
        "exp": now + exp_offset,
        "role": "authenticated",
    }
    if app_metadata is not None:
        payload["app_metadata"] = app_metadata
    if user_metadata is not None:
        payload["user_metadata"] = user_metadata
    if extra_claims:
        payload.update(extra_claims)
    return pyjwt.encode(payload, private_key, algorithm="RS256", headers={"kid": "kid-1"})


def build_verifier(
    private_key: rsa.RSAPrivateKey,
    *,
    status: int = 200,
    jwks_url: str | None = JWKS_URL,
) -> SupabaseJWTVerifier:
    def handler(request: httpx.Request) -> httpx.Response:
        body = {"keys": [make_jwk(private_key)]} if status == 200 else {}
        return httpx.Response(status_code=status, json=body)

    return SupabaseJWTVerifier(
        jwks_url=jwks_url,
        issuer=ISSUER,
        audience=AUDIENCE,
        transport=httpx.MockTransport(handler),
        fetch_timeout=2.0,
    )


def build_app() -> FastAPI:
    """App exposing /me (any authenticated user) and role-gated routes."""
    app = FastAPI()

    @app.get("/me")
    async def me(user: security.CurrentUser = Depends(security.get_current_user)) -> dict:
        return {"sub": user.sub, "role": user.role}

    @app.get("/student-only")
    async def student_only(
        user: security.CurrentUser = Depends(security.require_student),
    ) -> dict:
        return {"ok": True, "role": user.role}

    @app.get("/staff-only")
    async def staff_only(user: security.CurrentUser = Depends(security.require_staff)) -> dict:
        return {"ok": True, "role": user.role}

    @app.get("/admin-only")
    async def admin_only(user: security.CurrentUser = Depends(security.require_admin)) -> dict:
        return {"ok": True, "role": user.role}

    return app


@pytest.fixture
def make_client(monkeypatch: pytest.MonkeyPatch):
    """Factory: install a verifier and return a TestClient for the test app."""

    def _make(verifier: SupabaseJWTVerifier) -> TestClient:
        monkeypatch.setattr(security, "get_verifier", lambda: verifier)
        return TestClient(build_app())

    return _make


# --- token extraction / rejection ------------------------------------------
async def test_missing_token_rejected(private_key: rsa.RSAPrivateKey, make_client: Any) -> None:
    client = make_client(build_verifier(private_key))
    response = client.get("/me")
    assert response.status_code == 401
    assert response.headers.get("www-authenticate", "").startswith("Bearer")


async def test_non_bearer_scheme_rejected(private_key: rsa.RSAPrivateKey, make_client: Any) -> None:
    client = make_client(build_verifier(private_key))
    response = client.get("/me", headers={"Authorization": "Basic dXNlcjpwYXNz"})
    assert response.status_code == 401


async def test_garbage_token_rejected(private_key: rsa.RSAPrivateKey, make_client: Any) -> None:
    client = make_client(build_verifier(private_key))
    response = client.get("/me", headers={"Authorization": "Bearer not-a-token"})
    assert response.status_code == 401


async def test_expired_token_rejected(private_key: rsa.RSAPrivateKey, make_client: Any) -> None:
    client = make_client(build_verifier(private_key))
    token = make_token(private_key, exp_offset=-3600)
    response = client.get("/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


async def test_wrong_audience_rejected(private_key: rsa.RSAPrivateKey, make_client: Any) -> None:
    client = make_client(build_verifier(private_key))
    now = int(time.time())
    token = pyjwt.encode(
        {"iss": ISSUER, "aud": "other", "sub": "u", "iat": now, "exp": now + 60},
        private_key,
        algorithm="RS256",
        headers={"kid": "kid-1"},
    )
    response = client.get("/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


async def test_valid_token_accepted(private_key: rsa.RSAPrivateKey, make_client: Any) -> None:
    client = make_client(build_verifier(private_key))
    token = make_token(private_key, app_metadata={"role": "student"})
    response = client.get("/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    body = response.json()
    assert body["sub"] == "user-uuid-1"
    assert body["role"] == "student"


async def test_token_never_echoed_in_response(
    private_key: rsa.RSAPrivateKey, make_client: Any
) -> None:
    client = make_client(build_verifier(private_key))
    token = make_token(private_key, app_metadata={"role": "student"})
    response = client.get("/me", headers={"Authorization": f"Bearer {token}"})
    assert token not in response.text


# --- infrastructure failures fail closed -----------------------------------
async def test_jwks_unavailable_returns_503(
    private_key: rsa.RSAPrivateKey, make_client: Any
) -> None:
    client = make_client(build_verifier(private_key, status=500))
    token = make_token(private_key)
    response = client.get("/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 503


async def test_missing_configuration_returns_503(make_client: Any) -> None:
    verifier = SupabaseJWTVerifier(
        jwks_url=None,
        issuer=None,
        audience=None,
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json={"keys": []})),
    )
    client = make_client(verifier)
    response = client.get("/me", headers={"Authorization": "Bearer whatever"})
    assert response.status_code == 503


# --- role interface (fail closed) -------------------------------------------
async def test_staff_role_allowed_on_staff_route(
    private_key: rsa.RSAPrivateKey, make_client: Any
) -> None:
    client = make_client(build_verifier(private_key))
    token = make_token(private_key, app_metadata={"role": "staff"})
    response = client.get("/staff-only", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200


async def test_wrong_role_forbidden(private_key: rsa.RSAPrivateKey, make_client: Any) -> None:
    client = make_client(build_verifier(private_key))
    token = make_token(private_key, app_metadata={"role": "student"})
    assert (
        client.get("/staff-only", headers={"Authorization": f"Bearer {token}"}).status_code == 403
    )
    assert (
        client.get("/admin-only", headers={"Authorization": f"Bearer {token}"}).status_code == 403
    )


async def test_missing_app_role_fails_closed(
    private_key: rsa.RSAPrivateKey, make_client: Any
) -> None:
    client = make_client(build_verifier(private_key))
    token = make_token(private_key)  # no app_metadata at all
    response = client.get("/staff-only", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403


async def test_default_role_claim_is_not_used_for_authorization(
    private_key: rsa.RSAPrivateKey, make_client: Any
) -> None:
    """Supabase's default ``role`` claim ('authenticated') must grant nothing."""
    client = make_client(build_verifier(private_key))
    token = make_token(private_key, extra_claims={"role": "authenticated"})
    response = client.get("/staff-only", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403


async def test_user_metadata_role_is_not_trusted(
    private_key: rsa.RSAPrivateKey, make_client: Any
) -> None:
    """User-editable user_metadata must never grant a role."""
    client = make_client(build_verifier(private_key))
    token = make_token(private_key, user_metadata={"role": "admin"})
    response = client.get("/admin-only", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403


async def test_admin_role_allowed_on_admin_route(
    private_key: rsa.RSAPrivateKey, make_client: Any
) -> None:
    client = make_client(build_verifier(private_key))
    token = make_token(private_key, app_metadata={"role": "admin"})
    response = client.get("/admin-only", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200


def test_trusted_app_role_helper() -> None:
    assert security.trusted_app_role({"app_metadata": {"role": "staff"}}) == "staff"
    assert security.trusted_app_role({"app_metadata": {"role": "  "}}) is None
    assert security.trusted_app_role({"app_metadata": {}}) is None
    assert security.trusted_app_role({}) is None
    assert security.trusted_app_role({"app_metadata": "not-a-dict"}) is None
    assert security.trusted_app_role({"role": "authenticated"}) is None
    assert security.trusted_app_role({"user_metadata": {"role": "admin"}}) is None
