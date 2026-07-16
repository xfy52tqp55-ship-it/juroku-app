"""Test-only JWT signer plus a matching verifier.

Lets UT and SIT exercise the *real* verification path (signature, exp, aud,
iss) with a local RSA keypair — no live Supabase, per TESTING.md.
"""
from __future__ import annotations

import time
import uuid
from typing import Any

import jwt
from app.core.security import JwtVerifier
from cryptography.hazmat.primitives.asymmetric import rsa

TEST_ISSUER = "https://test.supabase.co/auth/v1"
TEST_AUDIENCE = "authenticated"


class TokenFactory:
    """Signs tokens with a private key and exposes the matching verifier."""

    def __init__(self) -> None:
        self._private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self._public_key = self._private_key.public_key()

    @property
    def verifier(self) -> JwtVerifier:
        return JwtVerifier(
            issuer=TEST_ISSUER,
            audience=TEST_AUDIENCE,
            algorithms=("RS256",),
            public_key=self._public_key,
        )

    def mint(
        self,
        *,
        sub: str | None = None,
        email: str = "user@example.com",
        audience: str = TEST_AUDIENCE,
        issuer: str = TEST_ISSUER,
        expires_in: int = 3600,
        is_admin: bool = False,
        extra: dict[str, Any] | None = None,
    ) -> str:
        now = int(time.time())
        payload: dict[str, Any] = {
            "sub": sub or str(uuid.uuid4()),
            "email": email,
            "aud": audience,
            "iss": issuer,
            "iat": now,
            "exp": now + expires_in,
        }
        if is_admin:
            payload["is_admin"] = True
        if extra:
            payload.update(extra)
        return jwt.encode(payload, self._private_key, algorithm="RS256")
