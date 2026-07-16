"""Shared fixtures and automatic test tiering.

Tiers (see TESTING.md):
  * unit        — tests/unit/,        no external infrastructure
  * integration — tests/integration/, real Postgres + Redis via testcontainers
"""
from __future__ import annotations

from collections.abc import AsyncIterator, Iterator

import pytest
from app.core.db import Base, get_session
from app.core.redis import get_redis
from app.main import app
from httpx import ASGITransport, AsyncClient
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool
from testcontainers.postgres import PostgresContainer
from testcontainers.redis import RedisContainer


def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    """Tag tests by directory so `-m unit` / `-m integration` work without boilerplate."""
    for item in items:
        path = str(item.fspath)
        if "/integration/" in path:
            item.add_marker(pytest.mark.integration)
        elif "/unit/" in path:
            item.add_marker(pytest.mark.unit)


# --- Session-scoped infrastructure (containers start once per test run) ---


@pytest.fixture(scope="session")
def postgres_url() -> Iterator[str]:
    with PostgresContainer("postgres:16-alpine", driver="asyncpg") as pg:
        yield pg.get_connection_url()


@pytest.fixture(scope="session")
def redis_url() -> Iterator[str]:
    with RedisContainer("redis:7-alpine") as rc:
        host = rc.get_container_host_ip()
        port = rc.get_exposed_port(6379)
        yield f"redis://{host}:{port}/0"


# --- Per-test database schema ---


@pytest.fixture
async def db_engine(postgres_url: str) -> AsyncIterator[AsyncEngine]:
    """Create a fresh schema per test for isolation.

    Uses ``Base.metadata.create_all`` while there are no migrations yet.
    Switches to ``alembic upgrade head`` in Step 2 so SIT exercises the real
    migration chain, per LLD §13.
    """
    engine = create_async_engine(postgres_url, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.fixture
async def client(db_engine: AsyncEngine, redis_url: str) -> AsyncIterator[AsyncClient]:
    """API client with DB + Redis dependencies pointed at testcontainers."""
    session_factory = async_sessionmaker(db_engine, expire_on_commit=False)
    test_redis: Redis = Redis.from_url(redis_url, decode_responses=True)

    async def _override_session() -> AsyncIterator[object]:
        async with session_factory() as session:
            yield session

    async def _override_redis() -> Redis:
        return test_redis

    app.dependency_overrides[get_session] = _override_session
    app.dependency_overrides[get_redis] = _override_redis

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            yield ac
    finally:
        await test_redis.aclose()
        app.dependency_overrides.clear()
