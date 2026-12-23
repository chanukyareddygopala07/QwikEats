"""FastAPI authentication and authorization dependencies.

``get_current_user`` extracts a ``Authorization: Bearer <token>`` header,
verifies the token against the project's Supabase JWKS
(:mod:`app.core.supabase_jwt`) and returns the validated claims as a
:class:`CurrentUser`. ``require_role`` provides the future role-based
authorization interface for student / staff / admin endpoints.

Design rules (M0.4):

* Tokens are verified (signature, algorithm, ``iss``, ``aud``, ``exp``,
  ``nbf``, ``sub``) before any claim is returned — unverified claims are
  never trusted.
* Missing, malformed, expired or mis-issued tokens are rejected with HTTP 401.
* Infrastructure failures (missing configuration, JWKS unreachable) fail
  closed with HTTP 503 — the API never falls back to accepting unverified
  tokens.
* The application role is read **only** from the server-managed
  ``app_metadata.role`` claim. Supabase's default ``role`` claim
  (``authenticated``) and user-editable ``user_metadata`` are never used for
  authorization.
* Tokens themselves are never logged.

No login/registration/OTP endpoints exist in M0.4 — this module only
provides the verification foundation for future endpoints.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict

from app.core.supabase_jwt import (
    AuthNotConfigured,
    JWKSUnavailable,
    TokenInvalid,
    get_verifier,
)

_bearer_scheme = HTTPBearer(auto_error=False, scheme_name="SupabaseJWT")


class CurrentUser(BaseModel):
    """Validated identity extracted from a verified Supabase JWT."""

    model_config = ConfigDict(frozen=True)

    sub: str
    role: str | None
    claims: dict[str, Any]


def trusted_app_role(claims: dict[str, Any]) -> str | None:
    """Return the server-managed application role, or ``None``.

    Reads ``app_metadata.role`` — written only by Supabase server-side
    (service role / custom access-token hook), never editable by the end
    user. Deliberately ignores:

    * the default ``role`` claim (``authenticated``) — it is an auth-internal
      role, not a QwikEats application role;
    * ``user_metadata`` — user-editable, therefore untrusted for authorization.
    """
    app_metadata = claims.get("app_metadata")
    if isinstance(app_metadata, dict):
        role = app_metadata.get("role")
        if isinstance(role, str) and role.strip():
            return role.strip()
    return None


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> CurrentUser:
    """FastAPI dependency: extract and verify the Supabase Bearer token.

    Raises:
        HTTPException 401 — missing/malformed/expired/invalid token.
        HTTPException 503 — verification cannot be established (missing
            configuration or JWKS unavailable); fails closed.
    """
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="Missing bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    verifier = get_verifier()
    try:
        claims = await verifier.verify(credentials.credentials)
    except AuthNotConfigured as exc:
        raise HTTPException(
            status_code=503,
            detail="Authentication is not configured",
        ) from exc
    except JWKSUnavailable as exc:
        raise HTTPException(
            status_code=503,
            detail="Authentication service temporarily unavailable",
        ) from exc
    except TokenInvalid as exc:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    return CurrentUser(
        sub=str(claims["sub"]),
        role=trusted_app_role(claims),
        claims=claims,
    )


def require_role(*roles: str) -> Callable[..., Awaitable[CurrentUser]]:
    """Build a dependency that allows only the given application roles.

    Fails closed: a verified user without a trusted ``app_metadata.role``
    claim (or with a role outside ``roles``) receives HTTP 403.
    """
    allowed = frozenset(roles)

    async def dependency(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if user.role is None or user.role not in allowed:
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        return user

    return dependency


#: Future role-based authorization interface (endpoints arrive in M0.5+).
require_student = require_role("student")
require_staff = require_role("staff")
require_admin = require_role("admin")
