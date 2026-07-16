"""Liveness/readiness endpoint: pings Postgres and Redis."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.redis import get_redis

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    database: bool
    redis: bool


@router.get("/health", response_model=HealthResponse)
async def health(
    session: AsyncSession = Depends(get_session),
    redis: Redis = Depends(get_redis),
) -> HealthResponse:
    db_ok = False
    redis_ok = False

    try:
        await session.execute(text("SELECT 1"))
        db_ok = True
    except Exception:  # noqa: BLE001 — health check reports, never raises.
        db_ok = False

    try:
        redis_ok = bool(await redis.ping())
    except Exception:  # noqa: BLE001
        redis_ok = False

    status: Literal["ok", "degraded"] = "ok" if (db_ok and redis_ok) else "degraded"
    return HealthResponse(status=status, database=db_ok, redis=redis_ok)
