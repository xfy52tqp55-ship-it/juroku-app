"""Shared async Redis client."""
from __future__ import annotations

from redis.asyncio import Redis

from app.core.config import get_settings

_settings = get_settings()

redis_client: Redis = Redis.from_url(
    str(_settings.redis_url),
    encoding="utf-8",
    decode_responses=True,
)


async def get_redis() -> Redis:
    """FastAPI dependency yielding the shared Redis client.

    Injected (not imported directly) so tests can override it via
    ``app.dependency_overrides``.
    """
    return redis_client
