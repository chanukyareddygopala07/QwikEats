"""Unit tests for Supabase JWT/JWKS verification.

All keys are generated locally for the tests and all JWKS responses are
mocked — no real project, network access or production token is involved.
"""

from __future__ import annotations

import base64
import json
import time
from typing import Any

import httpx2 as httpx
import jwt as pyjwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from app.core.supabase_jwt import (
    DEFAULT_ALLOWED_ALGORITHMS,
    FORCED_REFRESH_MIN_INTERVAL_SECONDS,
    AuthNotConfigured,
    JWKSUnavailable,
    SupabaseJWTVerifier,
    TokenInvalid,
)

ISSUER = "https://testproject.supabase.co/auth/v1"
AUDIENCE = "authenticated"
JWKS_URL = "https://testproject.supabase.co/auth/v1/.well-known/jwks.json"


# --- key / token helpers ----------------------------------------------------
@pytest.fixture(scope="module")
def private_key() -> rsa.RSAPrivateKey:
    """Generate an RSA keypair for signing test tokens."""
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(scope="module")
def second_private_key() -> rsa.RSAPrivateKey:
    """A second RSA keypair simulating a rotated signing key."""
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def make_jwk(private_key: rsa.RSAPrivateKey, kid: str) -> dict[str, Any]:
    """Build a public JWK entry for the JWKS document."""
    jwk = json.loads(RSAAlgorithm.to_jwk(private_key.public_key()))
    jwk.update({"kid": kid, "alg": "RS256", "use": "sig"})
    return jwk


def make_token(
    private_key: rsa.RSAPrivateKey,
    *,
    kid: str = "kid-1",
    issuer: str = ISSUER,
    audience: str = AUDIENCE,
    exp_offset: int = 3600,
    nbf_offset: int | None = None,
    subject: str | None = "user-uuid-1",
    extra_claims: dict[str, Any] | None = None,
    algorithm: str = "RS256",
) -> str:
    """Sign a Supabase-shaped access token with the given key."""
    now = int(time.time())
    payload: dict[str, Any] = {
        "iss": issuer,
        "aud": audience,
        "iat": now,
        "exp": now + exp_offset,
        "role": "authenticated",  # Supabase default claim — never used for authz
    }
    if nbf_offset is not None:
        payload["nbf"] = now + nbf_offset
    if subject is not None:
        payload["sub"] = subject
    if extra_claims:
        payload.update(extra_claims)
    return pyjwt.encode(payload, private_key, algorithm=algorithm, headers={"kid": kid})


def jwks_transport(
    state: dict[str, Any],
    calls: list[str],
) -> httpx.MockTransport:
    """MockTransport serving the JWKS document held in ``state``.

    ``state`` keys: ``payload`` (dict), ``status`` (int), ``raise_exc``
    (optional exception to raise instead of responding).
    """

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        exc = state.get("raise_exc")
        if exc is not None:
            raise exc
        return httpx.Response(
            status_code=int(state.get("status", 200)),
            json=state.get("payload", {"keys": []}),
        )

    return httpx.MockTransport(handler)


def make_verifier(state: dict[str, Any], calls: list[str], **overrides: Any) -> SupabaseJWTVerifier:
    kwargs: dict[str, Any] = {
        "jwks_url": JWKS_URL,
        "issuer": ISSUER,
        "audience": AUDIENCE,
        "cache_ttl": 600.0,
        "leeway": 60.0,
        "fetch_timeout": 2.0,
        "transport": jwks_transport(state, calls),
    }
    kwargs.update(overrides)
    return SupabaseJWTVerifier(**kwargs)


@pytest.fixture
def jwks_state(private_key: rsa.RSAPrivateKey) -> dict[str, Any]:
    return {"payload": {"keys": [make_jwk(private_key, "kid-1")]}, "status": 200}


@pytest.fixture
def fetch_calls() -> list[str]:
    return []


# --- happy path -------------------------------------------------------------
async def test_valid_token_returns_claims(
    private_key: rsa.RSAPrivateKey, jwks_state: dict[str, Any], fetch_calls: list[str]
) -> None:
    verifier = make_verifier(jwks_state, fetch_calls)
    token = make_token(private_key, extra_claims={"app_metadata": {"role": "staff"}})

    claims = await verifier.verify(token)

    assert claims["sub"] == "user-uuid-1"
    assert claims["iss"] == ISSUER
    assert claims["aud"] == AUDIENCE
    assert claims["app_metadata"]["role"] == "staff"
    await verifier.aclose()


async def test_jwks_fetched_once_then_cached(
    private_key: rsa.RSAPrivateKey, jwks_state: dict[str, Any], fetch_calls: list[str]
) -> None:
    verifier = make_verifier(jwks_state, fetch_calls)
    token = make_token(private_key)

    await verifier.verify(token)
    await verifier.verify(token)
    await verifier.verify(token)

    assert len(fetch_calls) == 1
    await verifier.aclose()


# --- claim validation -------------------------------------------------------
async def test_expired_token_rejected(
    private_key: rsa.RSAPrivateKey, jwks_state: dict[str, Any], fetch_calls: list[str]
) -> None:
    verifier = make_verifier(jwks_state, fetch_calls)
    token = make_token(private_key, exp_offset=-3600)

    with pytest.raises(TokenInvalid, match="expired"):
        await verifier.verify(token)
    await verifier.aclose()


async def test_expired_within_leeway_accepted(
    private_key: rsa.RSAPrivateKey, jwks_state: dict[str, Any], fetch_calls: list[str]
) -> None:
    verifier = make_verifier(jwks_state, fetch_calls)  # leeway=60
    token = make_token(private_key, exp_offset=-30)

    claims = await verifier.verify(token)
    assert claims["sub"] == "user-uuid-1"
    await verifier.aclose()


async def test_wrong_issuer_rejected(
    private_key: rsa.RSAPrivateKey, jwks_state: dict[str, Any], fetch_calls: list[str]
) -> None:
    verifier = make_verifier(jwks_state, fetch_calls)
    token = make_token(private_key, issuer="https://evil.example.co/auth/v1")

    with pytest.raises(TokenInvalid, match="issuer"):
        await verifier.verify(token)
    await verifier.aclose()


async def test_wrong_audience_rejected(
    private_key: rsa.RSAPrivateKey, jwks_state: dict[str, Any], fetch_calls: list[str]
) -> None:
    verifier = make_verifier(jwks_state, fetch_calls)
    token = make_token(private_key, audience="someone-else")

    with pytest.raises(TokenInvalid, match="audience"):
        await verifier.verify(token)
    await verifier.aclose()


async def test_nbf_in_future_rejected(
    private_key: rsa.RSAPrivateKey, jwks_state: dict[str, Any], fetch_calls: list[str]
) -> None:
    verifier = make_verifier(jwks_state, fetch_calls)
    token = make_token(private_key, nbf_offset=600)

    with pytest.raises(TokenInvalid, match="nbf"):
        await verifier.verify(token)
    await verifier.aclose()


async def test_missing_subject_rejected(
    private_key: rsa.RSAPrivateKey, jwks_state: dict[str, Any], fetch_calls: list[str]
) -> None:
    verifier = make_verifier(jwks_state, fetch_calls)
    token = make_token(private_key, subject=None)

    with pytest.raises(TokenInvalid):
        await verifier.verify(token)
    await verifier.aclose()


async def test_malformed_token_rejected(jwks_state: dict[str, Any], fetch_calls: list[str]) -> None:
    verifier = make_verifier(jwks_state, fetch_calls)

    with pytest.raises(TokenInvalid, match="malformed"):
        await verifier.verify("not-a-jwt")
    with pytest.raises(TokenInvalid, match="missing"):
        await verifier.verify(None)
    await verifier.aclose()


# --- algorithm enforcement --------------------------------------------------
async def test_hmac_algorithm_rejected_before_key_lookup(
    private_key: rsa.RSAPrivateKey, jwks_state: dict[str, Any], fetch_calls: list[str]
) -> None:
    verifier = make_verifier(jwks_state, fetch_calls)
    # Symmetric token: signed with a shared secret (must never be trusted).
    now = int(time.time())
    token = pyjwt.encode(
        {"iss": ISSUER, "aud": AUDIENCE, "sub": "u", "iat": now, "exp": now + 60},
        "legacy-shared-secret-too-long-for-hmac-256-tests",
        algorithm="HS256",
        headers={"kid": "kid-1"},
    )

    with pytest.raises(TokenInvalid, match="algorithm"):
        await verifier.verify(token)
    assert fetch_calls == [], "symmetric tokens must never trigger JWKS lookups"
    await verifier.aclose()


async def test_alg_none_rejected(jwks_state: dict[str, Any], fetch_calls: list[str]) -> None:
    verifier = make_verifier(jwks_state, fetch_calls)
    now = int(time.time())
    payload = {"iss": ISSUER, "aud": AUDIENCE, "sub": "u", "exp": now + 60, "iat": now}

    def b64(data: dict[str, Any]) -> str:
        raw = json.dumps(data, separators=(",", ":")).encode()
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()

    # Unsigned token: header.payload. with alg=none
    token = f"{b64({'alg': 'none', 'typ': 'JWT'})}.{b64(payload)}."

    with pytest.raises(TokenInvalid, match="algorithm"):
        await verifier.verify(token)
    assert fetch_calls == []
    await verifier.aclose()


# --- key id / rotation ------------------------------------------------------
async def test_unknown_kid_rejected(
    private_key: rsa.RSAPrivateKey, jwks_state: dict[str, Any], fetch_calls: list[str]
) -> None:
    verifier = make_verifier(jwks_state, fetch_calls)
    token = make_token(private_key, kid="unknown-kid")

    with pytest.raises(TokenInvalid, match="key id"):
        await verifier.verify(token)
    await verifier.aclose()


async def test_key_rotation_picked_up_via_forced_refresh(
    private_key: rsa.RSAPrivateKey,
    second_private_key: rsa.RSAPrivateKey,
    jwks_state: dict[str, Any],
    fetch_calls: list[str],
) -> None:
    verifier = make_verifier(jwks_state, fetch_calls)

    # Old key works first.
    old_token = make_token(private_key, kid="kid-1")
    await verifier.verify(old_token)
    assert len(fetch_calls) == 1

    # Signing key rotates: JWKS now only publishes the new key.
    jwks_state["payload"] = {"keys": [make_jwk(second_private_key, "kid-2")]}
    new_token = make_token(second_private_key, kid="kid-2")

    claims = await verifier.verify(new_token)
    assert claims["sub"] == "user-uuid-1"
    assert len(fetch_calls) == 2, "rotation must trigger exactly one forced refresh"
    await verifier.aclose()


async def test_forced_refresh_is_rate_limited(
    private_key: rsa.RSAPrivateKey, jwks_state: dict[str, Any], fetch_calls: list[str]
) -> None:
    verifier = make_verifier(jwks_state, fetch_calls)

    with pytest.raises(TokenInvalid, match="key id"):
        await verifier.verify(make_token(private_key, kid="ghost-1"))
    assert len(fetch_calls) == 2  # initial + forced refresh

    # Immediately afterwards another unknown kid must NOT trigger a new fetch.
    with pytest.raises(TokenInvalid, match="key id"):
        await verifier.verify(make_token(private_key, kid="ghost-2"))
    assert len(fetch_calls) == 2, "forced refreshes must be rate limited"
    assert FORCED_REFRESH_MIN_INTERVAL_SECONDS >= 1
    await verifier.aclose()


async def test_stale_cache_triggers_refresh(
    private_key: rsa.RSAPrivateKey, jwks_state: dict[str, Any], fetch_calls: list[str]
) -> None:
    clock = {"now": 1000.0}
    verifier = make_verifier(jwks_state, fetch_calls, now=lambda: clock["now"], cache_ttl=60.0)
    token = make_token(private_key)

    await verifier.verify(token)
    assert len(fetch_calls) == 1

    clock["now"] += 30.0
    await verifier.verify(token)
    assert len(fetch_calls) == 1, "cache not yet stale"

    clock["now"] += 31.0
    await verifier.verify(token)
    assert len(fetch_calls) == 2, "stale cache must refetch"
    await verifier.aclose()


# --- failure modes (fail closed) -------------------------------------------
async def test_missing_configuration_fails_closed() -> None:
    verifier = SupabaseJWTVerifier(
        jwks_url=None, issuer=None, audience=None, transport=httpx.MockTransport(lambda r: None)
    )
    with pytest.raises(AuthNotConfigured):
        await verifier.verify("anything")
    await verifier.aclose()


async def test_partial_configuration_fails_closed(
    private_key: rsa.RSAPrivateKey, fetch_calls: list[str], jwks_state: dict[str, Any]
) -> None:
    verifier = make_verifier(jwks_state, fetch_calls, issuer=None)
    with pytest.raises(AuthNotConfigured):
        await verifier.verify(make_token(private_key))
    await verifier.aclose()


async def test_jwks_network_failure_fails_closed(
    private_key: rsa.RSAPrivateKey, fetch_calls: list[str]
) -> None:
    state = {"raise_exc": httpx.ConnectError("connection refused")}
    verifier = make_verifier(state, fetch_calls)
    with pytest.raises(JWKSUnavailable):
        await verifier.verify(make_token(private_key))
    await verifier.aclose()


async def test_jwks_http_error_fails_closed(
    private_key: rsa.RSAPrivateKey, fetch_calls: list[str]
) -> None:
    state = {"status": 500, "payload": {"error": "boom"}}
    verifier = make_verifier(state, fetch_calls)
    with pytest.raises(JWKSUnavailable, match="500"):
        await verifier.verify(make_token(private_key))
    await verifier.aclose()


async def test_jwks_invalid_json_fails_closed(
    private_key: rsa.RSAPrivateKey, fetch_calls: list[str]
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"<html>not json</html>")

    verifier = make_verifier({"payload": {}}, fetch_calls, transport=httpx.MockTransport(handler))
    with pytest.raises(JWKSUnavailable, match="invalid JSON"):
        await verifier.verify(make_token(private_key))
    await verifier.aclose()


async def test_empty_jwks_fails_closed_symmetric_legacy_case(
    private_key: rsa.RSAPrivateKey, fetch_calls: list[str]
) -> None:
    """A project still on the legacy symmetric key exposes no public keys."""
    state = {"payload": {"keys": []}}
    verifier = make_verifier(state, fetch_calls)
    with pytest.raises(JWKSUnavailable, match="no signing keys"):
        await verifier.verify(make_token(private_key))
    await verifier.aclose()


async def test_jwks_with_only_unusable_keys_fails_closed(
    private_key: rsa.RSAPrivateKey, fetch_calls: list[str]
) -> None:
    bad = make_jwk(private_key, "kid-1")
    bad["n"] = "not-base64url"  # corrupt modulus
    state = {"payload": {"keys": [bad]}}
    verifier = make_verifier(state, fetch_calls)
    with pytest.raises(JWKSUnavailable, match="usable"):
        await verifier.verify(make_token(private_key))
    await verifier.aclose()


async def test_non_sig_keys_are_ignored(
    private_key: rsa.RSAPrivateKey, fetch_calls: list[str]
) -> None:
    enc_jwk = make_jwk(private_key, "enc-kid")
    enc_jwk["use"] = "enc"
    state = {"payload": {"keys": [enc_jwk]}}
    verifier = make_verifier(state, fetch_calls)
    with pytest.raises(JWKSUnavailable, match="usable"):
        await verifier.verify(make_token(private_key))
    await verifier.aclose()


async def test_allowed_algorithms_default_is_asymmetric() -> None:
    assert DEFAULT_ALLOWED_ALGORITHMS == ("RS256", "ES256")
