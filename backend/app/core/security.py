"""JWT verification primitives.

`core` owns token verification (no DB); the users module builds the
authenticated-user dependency on top. Keeps the boundary rule intact.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Any

import jwt
from fastapi.security import HTTPBearer
from jwt import PyJWKClient

from app.core.config import get_settings

# auto_error=False so we emit the standard 401 envelope ourselves.
bearer_scheme = HTTPBearer(auto_error=False)


class JwtVerifier:
    """Verifies a Supabase JWT against a JWKS endpoint (prod) or a static key (tests)."""

    def __init__(
        self,
        *,
        issuer: str | None,
        audience: str,
        algorithms: tuple[str, ...],
        jwks_client: PyJWKClient | None = None,
        public_key: Any = None,
        secret: str | None = None,
    ) -> None:
        self._issuer = issuer
        self._audience = audience
        self._algorithms = list(algorithms)
        self._jwks_client = jwks_client
        self._public_key = public_key
        self._secret = secret

    def verify(self, token: str) -> dict[str, Any]:
        """Return validated claims, or raise jwt.InvalidTokenError."""
        if self._jwks_client is not None:
            # PyJWKClient caches keys, so there is no network call on the hot path.
            key: Any = self._jwks_client.get_signing_key_from_jwt(token).key
        elif self._public_key is not None:
            key = self._public_key
        elif self._secret is not None:
            key = self._secret
        else:  # pragma: no cover - guarded by construction
            raise RuntimeError("JwtVerifier has no key source configured")

        return jwt.decode(
            token,
            key,
            algorithms=self._algorithms,
            audience=self._audience,
            issuer=self._issuer,
            options={"require": ["exp", "sub"]},
        )


@lru_cache
def get_jwt_verifier() -> JwtVerifier:
    """FastAPI dependency: the app-wide verifier. Overridden in tests.

    Prefers a shared HS256 secret (Supabase's default) when set; otherwise
    verifies asymmetric tokens against the JWKS endpoint.
    """
    settings = get_settings()
    if settings.supabase_jwt_secret:
        return JwtVerifier(
            issuer=settings.supabase_issuer,
            audience=settings.supabase_audience,
            algorithms=("HS256",),
            secret=settings.supabase_jwt_secret,
        )
    if settings.supabase_jwks_url:
        return JwtVerifier(
            issuer=settings.supabase_issuer,
            audience=settings.supabase_audience,
            algorithms=settings.supabase_jwt_algorithms,
            jwks_client=PyJWKClient(settings.supabase_jwks_url),
        )
    raise RuntimeError(
        "No Supabase JWT config; set SUPABASE_JWT_SECRET (HS256) or "
        "SUPABASE_JWKS_URL (asymmetric). See .env.example."
    )
