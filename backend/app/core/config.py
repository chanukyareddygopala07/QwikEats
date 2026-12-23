"""Application settings loaded from environment variables.

Environment variables (matched case-insensitively):

* ``APP_ENV``, ``APP_NAME``, ``APP_VERSION``, ``LOG_LEVEL``
* ``DATABASE_URL`` and pool settings (``DB_POOL_SIZE``, ``DB_MAX_OVERFLOW``,
  ``DB_POOL_TIMEOUT``, ``DB_POOL_PRE_PING``, ``DB_SSL_MODE``,
  ``DB_CONNECT_TIMEOUT``, ``DB_PING_TIMEOUT``)
* ``SUPABASE_URL``, ``SUPABASE_JWKS_URL``, ``SUPABASE_JWT_ISSUER``,
  ``SUPABASE_JWT_AUDIENCE``, ``JWT_LEEWAY``, ``JWKS_CACHE_TTL``,
  ``JWKS_FETCH_TIMEOUT``
* ``CORS_ORIGINS`` (comma separated list)

Security notes:

* No secret ever has a non-empty default. Real values live only in the
  Git-ignored ``backend/.env``.
* The Supabase service-role key is intentionally **not** a setting: M0.4 has
  no server-side requirement for it, and introducing it prematurely creates a
  credential that must be guarded everywhere it lands.
* Settings instances never render secrets; use
  :func:`app.db.session.redact_database_url` for display.
"""

from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

#: URL schemes accepted in ``DATABASE_URL``. ``postgres://`` and
#: ``postgresql://`` are normalised to ``postgresql+asyncpg://`` at engine
#: creation time (see :func:`app.db.session.normalize_database_url`).
ALLOWED_DATABASE_SCHEMES = frozenset(
    {
        "postgresql+asyncpg",
        "postgresql+psycopg",
        "postgresql+pg8000",
        "postgresql",
        "postgres",
    }
)

#: SSL modes accepted by asyncpg (and therefore by ``DB_SSL_MODE``).
ALLOWED_SSL_MODES = frozenset({"disable", "allow", "prefer", "require", "verify-ca", "verify-full"})


class Settings(BaseSettings):
    """Pydantic Settings for the QwikEats backend."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "QwikEats"
    app_version: str = "0.1.0"
    app_env: str = "development"
    log_level: str = "INFO"

    # --- Database -----------------------------------------------------------
    database_url: str | None = None
    db_pool_size: int = 5
    db_max_overflow: int = 5
    db_pool_timeout: int = 30
    db_pool_pre_ping: bool = True
    db_ssl_mode: str = "require"
    db_connect_timeout: float = 10.0
    db_ping_timeout: float = 5.0

    # --- Supabase Auth (JWT verification) -----------------------------------
    supabase_url: str | None = None
    supabase_jwks_url: str | None = None
    supabase_jwt_issuer: str | None = None
    supabase_jwt_audience: str = "authenticated"
    jwt_leeway: int = 60
    jwks_cache_ttl: int = 600
    jwks_fetch_timeout: float = 5.0

    cors_origins: str = ""

    # --- Validators ---------------------------------------------------------
    @field_validator("database_url")
    @classmethod
    def _validate_database_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        url = value.strip()
        if not url:
            return None
        scheme = url.split("://", 1)[0]
        if scheme not in ALLOWED_DATABASE_SCHEMES:
            raise ValueError(
                f"DATABASE_URL scheme {scheme!r} is not supported; "
                f"use one of: {', '.join(sorted(ALLOWED_DATABASE_SCHEMES))}"
            )
        return url

    @field_validator("db_ssl_mode")
    @classmethod
    def _validate_ssl_mode(cls, value: str) -> str:
        mode = value.strip().lower()
        if mode not in ALLOWED_SSL_MODES:
            raise ValueError(
                f"DB_SSL_MODE {value!r} is not supported; "
                f"use one of: {', '.join(sorted(ALLOWED_SSL_MODES))}"
            )
        return mode

    @field_validator("db_pool_size", "db_max_overflow", "db_pool_timeout")
    @classmethod
    def _validate_positive(cls, value: int) -> int:
        if value < 0:
            raise ValueError("pool settings must be >= 0")
        return value

    @field_validator("supabase_url", "supabase_jwks_url", "supabase_jwt_issuer")
    @classmethod
    def _strip_optional_urls(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip().rstrip("/")
        return stripped or None

    # --- Derived values -----------------------------------------------------
    @property
    def cors_origin_list(self) -> list[str]:
        """Return the configured CORS origins as a list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def jwks_endpoint(self) -> str | None:
        """JWKS URL: explicit setting, else derived from ``SUPABASE_URL``.

        Expected Supabase layout::

            https://<project-ref>.supabase.co/auth/v1/.well-known/jwks.json
        """
        if self.supabase_jwks_url:
            return self.supabase_jwks_url
        if self.supabase_url:
            return f"{self.supabase_url}/auth/v1/.well-known/jwks.json"
        return None

    @property
    def jwt_issuer(self) -> str | None:
        """JWT ``iss`` claim: explicit setting, else derived from ``SUPABASE_URL``.

        Supabase issues tokens with ``iss = https://<project-ref>.supabase.co/auth/v1``.
        """
        if self.supabase_jwt_issuer:
            return self.supabase_jwt_issuer
        if self.supabase_url:
            return f"{self.supabase_url}/auth/v1"
        return None

    @property
    def auth_configured(self) -> bool:
        """True when enough configuration exists to attempt JWT verification."""
        return bool(self.jwks_endpoint and self.jwt_issuer)


@lru_cache
def get_settings() -> Settings:
    """Return the cached application settings instance."""
    return Settings()
