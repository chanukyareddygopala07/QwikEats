"""Supabase JWT verification via JWKS (fail-closed).

Architecture (M0.4)::

    Client application
           |
           | Authorization: Bearer <access_token>
           v
    FastAPI authentication dependency (app.core.security)
           v
    SupabaseJWTVerifier.verify()          <- this module
           v
    JWKS public signing keys              (cached, rotation-aware)
           v
    Validated JWT claims (iss / aud / exp / nbf / sub / signature)
           v
    Future role-based authorization (trusted server-managed claims only)

Security properties:

* **Fail closed** — if configuration is missing, the JWKS endpoint is
  unreachable, or the JWKS contains no usable keys, verification raises;
  unverified claims are never returned or trusted.
* **Signature verified before claims** — ``jwt.decode`` is only ever called
  with a key resolved from the JWKS for the token's ``kid``.
* **Algorithm allow-list** — only asymmetric algorithms expected from Supabase
  signing keys (``RS256``/``ES256`` by default); ``alg=none`` and symmetric
  algorithms are rejected before any key lookup.
* **Rotation-aware** — an unknown ``kid`` triggers one rate-limited JWKS
  refresh, so newly rotated keys are picked up without restarts.
* **No token material in logs or exceptions** — errors carry short, static
  reason strings only.

Supabase references:

* https://supabase.com/docs/guides/auth/jwts
* https://supabase.com/docs/guides/auth/signing-keys

Note: the JWKS endpoint only exposes keys for asymmetric signing algorithms.
Projects still on the legacy symmetric (HS256) signing key will return an
empty/unusable JWKS; in that case verification fails closed and the dashboard
action required is documented in ``docs/M0.4_SUPABASE_INTEGRATION_REPORT.md``.
This module never embeds a JWT secret and never disables verification.
"""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any

import httpx2 as httpx
import structlog
from jwt import decode as jwt_decode
from jwt import get_unverified_header
from jwt.algorithms import ECAlgorithm, RSAAlgorithm
from jwt.exceptions import (
    ExpiredSignatureError,
    ImmatureSignatureError,
    InvalidAudienceError,
    InvalidIssuerError,
    InvalidTokenError,
    MissingRequiredClaimError,
)

from app.core.config import get_settings

logger = structlog.get_logger(__name__)

#: Asymmetric algorithms accepted from Supabase signing keys.
DEFAULT_ALLOWED_ALGORITHMS: tuple[str, ...] = ("RS256", "ES256")

#: Minimum seconds between forced (unknown-kid) JWKS refreshes. Prevents an
#: attacker with garbage ``kid`` values from hammering the JWKS endpoint.
FORCED_REFRESH_MIN_INTERVAL_SECONDS = 30.0


class AuthError(Exception):
    """Base class for authentication infrastructure errors."""

    code: str = "auth_error"


class AuthNotConfigured(AuthError):
    """JWT verification cannot run because configuration is missing."""

    code = "auth_not_configured"


class JWKSUnavailable(AuthError):
    """The JWKS endpoint could not be used to establish trust."""

    code = "jwks_unavailable"


class TokenInvalid(AuthError):
    """The presented token failed validation."""

    code = "invalid_token"


def _jwk_to_public_key(jwk: dict[str, Any]) -> Any:
    """Convert a JWK dict into a PyJWT-compatible public key object."""
    alg = str(jwk.get("alg", ""))
    serialized = json.dumps(jwk)
    if alg.startswith(("RS", "PS")):
        return RSAAlgorithm.from_jwk(serialized)
    if alg.startswith("ES"):
        return ECAlgorithm.from_jwk(serialized)
    raise ValueError(f"unsupported JWK algorithm {alg!r}")


class SupabaseJWTVerifier:
    """Verifies Supabase access tokens against the project's JWKS endpoint."""

    def __init__(
        self,
        *,
        jwks_url: str | None,
        issuer: str | None,
        audience: str | None,
        allowed_algorithms: tuple[str, ...] = DEFAULT_ALLOWED_ALGORITHMS,
        cache_ttl: float = 600.0,
        leeway: float = 60.0,
        fetch_timeout: float = 5.0,
        client: httpx.AsyncClient | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        now: Any = time.monotonic,
    ) -> None:
        self.jwks_url = jwks_url
        self.issuer = issuer
        self.audience = audience
        self.allowed_algorithms = allowed_algorithms
        self.cache_ttl = cache_ttl
        self.leeway = leeway
        self._now = now
        self._keys: dict[str, Any] = {}
        self._fetched_at: float | None = None
        self._last_forced_refresh: float | None = None
        self._refresh_lock = asyncio.Lock()
        self._client = client or httpx.AsyncClient(
            transport=transport,
            timeout=fetch_timeout,
            follow_redirects=False,
        )
        self._owns_client = client is None

    # --- configuration ------------------------------------------------------
    @property
    def configured(self) -> bool:
        """True when JWKS URL, issuer and audience are all present."""
        return bool(self.jwks_url and self.issuer and self.audience)

    # --- JWKS handling ------------------------------------------------------
    async def _fetch_jwks(self) -> None:
        """Fetch and parse the JWKS. Raises ``AuthError`` subclasses."""
        if not self.jwks_url:  # pragma: no cover - guarded by configured
            raise AuthNotConfigured("JWKS URL is not configured")
        try:
            response = await self._client.get(self.jwks_url)
        except httpx.HTTPError as exc:
            raise JWKSUnavailable("JWKS endpoint is unreachable") from exc
        if response.status_code != 200:
            raise JWKSUnavailable(f"JWKS endpoint returned HTTP {response.status_code}")
        try:
            payload = response.json()
        except ValueError as exc:
            raise JWKSUnavailable("JWKS endpoint returned invalid JSON") from exc
        raw_keys = payload.get("keys") if isinstance(payload, dict) else None
        if not isinstance(raw_keys, list) or not raw_keys:
            # Supabase projects on the legacy symmetric signing key expose no
            # public keys here. Fail closed; do not disable verification.
            raise JWKSUnavailable(
                "JWKS contains no signing keys (project may still use a legacy "
                "symmetric signing key; generate a signing key in the Supabase dashboard)"
            )

        parsed: dict[str, Any] = {}
        for raw in raw_keys:
            if not isinstance(raw, dict):
                continue
            use = raw.get("use")
            if use is not None and use != "sig":
                continue
            kid = raw.get("kid")
            alg = str(raw.get("alg", ""))
            if not isinstance(kid, str) or not kid or alg not in self.allowed_algorithms:
                continue
            try:
                parsed[kid] = _jwk_to_public_key(raw)
            except Exception:  # noqa: BLE001 - skip unusable keys, keep the rest
                logger.warning("skipping unusable JWK entry", kid_present=bool(kid))
                continue
        if not parsed:
            raise JWKSUnavailable("JWKS contains no usable signing keys")
        self._keys = parsed
        self._fetched_at = self._now()
        logger.info("JWKS refreshed", key_count=len(parsed))

    async def _refresh(self, *, force: bool = False) -> None:
        """Refresh cached keys when stale, or when ``force`` is set.

        Forced refreshes are rate limited so repeated unknown ``kid`` values
        cannot cause a request flood against the JWKS endpoint.
        """
        async with self._refresh_lock:
            now = self._now()
            if not force:
                if self._fetched_at is not None and now - self._fetched_at < self.cache_ttl:
                    return
            else:
                if (
                    self._last_forced_refresh is not None
                    and now - self._last_forced_refresh < FORCED_REFRESH_MIN_INTERVAL_SECONDS
                ):
                    return  # rate-limited: keep existing keys
                self._last_forced_refresh = now
            await self._fetch_jwks()

    async def _resolve_key(self, kid: str) -> Any:
        """Resolve the public key for ``kid``, refreshing JWKS if needed."""
        await self._refresh()
        if kid in self._keys:
            return self._keys[kid]
        # Unknown kid: signing keys may have rotated since the last fetch.
        await self._refresh(force=True)
        if kid in self._keys:
            return self._keys[kid]
        raise TokenInvalid("unknown key id")

    # --- verification -------------------------------------------------------
    async def verify(self, token: str | None) -> dict[str, Any]:
        """Verify ``token`` and return its validated claims.

        Raises:

        * :class:`AuthNotConfigured` — verification settings are missing.
        * :class:`JWKSUnavailable` — trust could not be established
          (network failure, bad status, empty/unusable JWKS).
        * :class:`TokenInvalid` — the token itself is malformed, expired,
          mis-issuered, mis-audience'd, signed by an unknown key or an
          unsupported algorithm.

        No exception or log line ever contains the token.
        """
        if not self.configured:
            raise AuthNotConfigured(
                "JWT verification is not configured "
                "(set SUPABASE_URL or SUPABASE_JWKS_URL / SUPABASE_JWT_ISSUER)"
            )
        if not token or not isinstance(token, str):
            raise TokenInvalid("missing token")

        try:
            header = get_unverified_header(token)
        except (InvalidTokenError, ValueError) as exc:
            raise TokenInvalid("malformed token") from exc

        alg = header.get("alg")
        if not isinstance(alg, str) or alg not in self.allowed_algorithms:
            raise TokenInvalid("unsupported signing algorithm")
        kid = header.get("kid")
        if not isinstance(kid, str) or not kid:
            raise TokenInvalid("missing key id")

        key = await self._resolve_key(kid)

        try:
            claims = jwt_decode(
                token,
                key=key,
                algorithms=list(self.allowed_algorithms),
                audience=self.audience,
                issuer=self.issuer,
                leeway=self.leeway,
                options={
                    "require": ["exp", "sub", "iss", "aud"],
                    "verify_signature": True,
                    "verify_exp": True,
                    "verify_nbf": True,
                    "verify_iss": True,
                    "verify_aud": True,
                },
            )
        except ExpiredSignatureError as exc:
            raise TokenInvalid("token expired") from exc
        except ImmatureSignatureError as exc:
            raise TokenInvalid("token not yet valid (nbf)") from exc
        except InvalidAudienceError as exc:
            raise TokenInvalid("invalid audience") from exc
        except InvalidIssuerError as exc:
            raise TokenInvalid("invalid issuer") from exc
        except MissingRequiredClaimError as exc:
            raise TokenInvalid("missing required claim") from exc
        except InvalidTokenError as exc:
            raise TokenInvalid("token validation failed") from exc

        if not str(claims.get("sub") or "").strip():
            raise TokenInvalid("missing subject")
        return claims

    async def aclose(self) -> None:
        """Close the HTTP client when this verifier owns it."""
        if self._owns_client:
            await self._client.aclose()


# --- process-wide verifier lifecycle ----------------------------------------
_verifier: SupabaseJWTVerifier | None = None


def get_verifier() -> SupabaseJWTVerifier:
    """Return the process-wide verifier, built lazily from settings."""
    global _verifier
    if _verifier is None:
        settings = get_settings()
        _verifier = SupabaseJWTVerifier(
            jwks_url=settings.jwks_endpoint,
            issuer=settings.jwt_issuer,
            audience=settings.supabase_jwt_audience,
            cache_ttl=settings.jwks_cache_ttl,
            leeway=settings.jwt_leeway,
            fetch_timeout=settings.jwks_fetch_timeout,
        )
    return _verifier


async def aclose_verifier() -> None:
    """Close and drop the process-wide verifier (called on app shutdown)."""
    global _verifier
    if _verifier is not None:
        await _verifier.aclose()
        _verifier = None


def reset_verifier() -> None:
    """Drop the process-wide verifier without closing it (test helper)."""
    global _verifier
    _verifier = None
