"""Unit tier: JWT verification rules, in-memory keys, no infrastructure."""
from __future__ import annotations

import pytest
from jwt import InvalidTokenError

from tests.support.jwt import TokenFactory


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
