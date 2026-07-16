"""Unit tier: JWT verification rules, in-memory keys, no infrastructure."""
from __future__ import annotations

import time
import uuid

import jwt
import pytest
from app.core.security import JwtVerifier
from jwt import InvalidTokenError

from tests.support.jwt import TEST_AUDIENCE, TEST_ISSUER, TokenFactory


def _hs256_token(secret: str, **overrides: object) -> str:
    payload: dict[str, object] = {
        "sub": str(uuid.uuid4()),
        "email": "h@example.com",
        "aud": TEST_AUDIENCE,
        "iss": TEST_ISSUER,
        "exp": int(time.time()) + 3600,
    }
    payload.update(overrides)
    return jwt.encode(payload, secret, algorithm="HS256")


def test_hs256_secret_token_verifies() -> None:
    secret = "super-secret-jwt-token-with-at-least-32-characters-long"
    verifier = JwtVerifier(
        issuer=TEST_ISSUER, audience=TEST_AUDIENCE, algorithms=("HS256",), secret=secret
    )
    claims = verifier.verify(_hs256_token(secret))
    assert claims["email"] == "h@example.com"


def test_hs256_wrong_secret_rejected() -> None:
    token = _hs256_token("secret-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa")
    verifier = JwtVerifier(
        issuer=TEST_ISSUER,
        audience=TEST_AUDIENCE,
        algorithms=("HS256",),
        secret="secret-bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
    )
    with pytest.raises(InvalidTokenError):
        verifier.verify(token)


def test_valid_token_verifies() -> None:
    factory = TokenFactory()
    token = factory.mint(email="a@example.com")
    claims = factory.verifier.verify(token)
    assert claims["email"] == "a@example.com"
    assert claims["aud"] == "authenticated"


def test_expired_token_rejected() -> None:
    factory = TokenFactory()
    token = factory.mint(expires_in=-10)
    with pytest.raises(InvalidTokenError):
        factory.verifier.verify(token)


def test_wrong_audience_rejected() -> None:
    factory = TokenFactory()
    token = factory.mint(audience="some-other-service")
    with pytest.raises(InvalidTokenError):
        factory.verifier.verify(token)


def test_wrong_issuer_rejected() -> None:
    factory = TokenFactory()
    token = factory.mint(issuer="https://evil.example.com/auth/v1")
    with pytest.raises(InvalidTokenError):
        factory.verifier.verify(token)


def test_tampered_payload_rejected() -> None:
    factory = TokenFactory()
    token = factory.mint()
    # Flip a character inside the payload segment so the signature no longer matches.
    i = len(token) // 2
    tampered = token[:i] + ("a" if token[i] != "a" else "b") + token[i + 1 :]
    with pytest.raises(InvalidTokenError):
        factory.verifier.verify(tampered)


def test_token_from_other_key_rejected() -> None:
    signer = TokenFactory()
    other = TokenFactory()
    token = signer.mint()
    with pytest.raises(InvalidTokenError):
        other.verifier.verify(token)
