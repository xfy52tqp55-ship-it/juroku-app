"""Integration tier: /me flow against real Postgres + Redis, faked JWT."""
from __future__ import annotations

import uuid

from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.support.jwt import TokenFactory


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def test_me_requires_token(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/me")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "unauthorized"


async def test_patch_me_sets_username(client: AsyncClient, token_factory: TokenFactory) -> None:
    token = token_factory.mint(sub=str(uuid.uuid4()), email="uname@example.com")
    await client.get("/api/v1/me", headers=_auth(token))  # JIT create

    resp = await client.patch("/api/v1/me", headers=_auth(token), json={"username": "ada_l"})
    assert resp.status_code == 200
    assert resp.json()["username"] == "ada_l"

    again = await client.get("/api/v1/me", headers=_auth(token))
    assert again.json()["username"] == "ada_l"


async def test_username_must_be_unique(client: AsyncClient, token_factory: TokenFactory) -> None:
    first = token_factory.mint(sub=str(uuid.uuid4()), email="first@example.com")
    second = token_factory.mint(sub=str(uuid.uuid4()), email="second@example.com")
    for tok in (first, second):
        await client.get("/api/v1/me", headers=_auth(tok))  # JIT create both

    ok = await client.patch("/api/v1/me", headers=_auth(first), json={"username": "taken"})
    assert ok.status_code == 200

    clash = await client.patch("/api/v1/me", headers=_auth(second), json={"username": "taken"})
    assert clash.status_code == 409
    assert clash.json()["error"]["code"] == "username_taken"


async def test_invalid_username_rejected(client: AsyncClient, token_factory: TokenFactory) -> None:
    token = token_factory.mint(sub=str(uuid.uuid4()), email="bad@example.com")
    await client.get("/api/v1/me", headers=_auth(token))

    resp = await client.patch("/api/v1/me", headers=_auth(token), json={"username": "Bad Name"})
    assert resp.status_code == 422


async def test_me_rejects_invalid_token(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/me", headers=_auth("not-a-jwt"))
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "unauthorized"


async def test_me_jit_creates_user(client: AsyncClient, token_factory: TokenFactory) -> None:
    sub = str(uuid.uuid4())
    token = token_factory.mint(sub=sub, email="new@example.com")
    resp = await client.get("/api/v1/me", headers=_auth(token))
    assert resp.status_code == 200
    body = resp.json()
    assert body == {
        "id": sub,
        "email": "new@example.com",
        "username": None,
        "display_name": None,
        "status": "active",
    }


async def test_me_is_idempotent(client: AsyncClient, token_factory: TokenFactory) -> None:
    token = token_factory.mint(sub=str(uuid.uuid4()), email="dup@example.com")
    first = await client.get("/api/v1/me", headers=_auth(token))
    second = await client.get("/api/v1/me", headers=_auth(token))
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()


async def test_patch_me_updates_display_name(
    client: AsyncClient, token_factory: TokenFactory
) -> None:
    token = token_factory.mint(sub=str(uuid.uuid4()), email="edit@example.com")
    await client.get("/api/v1/me", headers=_auth(token))  # JIT create

    resp = await client.patch(
        "/api/v1/me", headers=_auth(token), json={"display_name": "Ada"}
    )
    assert resp.status_code == 200
    assert resp.json()["display_name"] == "Ada"

    # Persisted for the next request.
    again = await client.get("/api/v1/me", headers=_auth(token))
    assert again.json()["display_name"] == "Ada"


async def test_delete_me_soft_deletes_then_forbidden(
    client: AsyncClient, token_factory: TokenFactory
) -> None:
    token = token_factory.mint(sub=str(uuid.uuid4()), email="gone@example.com")
    await client.get("/api/v1/me", headers=_auth(token))  # JIT create

    deleted = await client.delete("/api/v1/me", headers=_auth(token))
    assert deleted.status_code == 204

    # A soft-deleted account is rejected even with a still-valid token.
    after = await client.get("/api/v1/me", headers=_auth(token))
    assert after.status_code == 403
    assert after.json()["error"]["code"] == "account_deleted"


async def test_banned_user_forbidden(
    client: AsyncClient, db_engine: AsyncEngine, token_factory: TokenFactory
) -> None:
    sub = str(uuid.uuid4())
    token = token_factory.mint(sub=sub, email="ban@example.com")
    await client.get("/api/v1/me", headers=_auth(token))  # JIT create

    async with db_engine.begin() as conn:
        await conn.execute(
            text("UPDATE users SET status = 'banned' WHERE id = :id"), {"id": sub}
        )

    resp = await client.get("/api/v1/me", headers=_auth(token))
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "account_banned"
