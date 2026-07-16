"""Integration tier: /health against real Postgres + Redis (testcontainers)."""
from __future__ import annotations

from httpx import AsyncClient


async def test_health_ok_with_live_infra(client: AsyncClient) -> None:
    resp = await client.get("/health")
    assert resp.status_code == 200

    body = resp.json()
    assert body == {"status": "ok", "database": True, "redis": True}


async def test_health_sets_request_id_header(client: AsyncClient) -> None:
    resp = await client.get("/health")
    assert resp.headers.get("X-Request-ID")
