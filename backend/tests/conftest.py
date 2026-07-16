"""Shared fixtures and automatic test tiering.

Tiers (see TESTING.md):
  * unit        — tests/unit/,        no external infrastructure
  * integration — tests/integration/, real Postgres + Redis via testcontainers
"""
from __future__ import annotations

import os
import time
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from app.core.config import get_settings
from app.core.db import Base, get_session
from app.core.redis import get_redis
from app.core.security import get_jwt_verifier
from app.core.storage import S3Storage, build_s3_client, get_storage
from app.main import app
from httpx import ASGITransport, AsyncClient
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool
from testcontainers.core.container import DockerContainer
from testcontainers.postgres import PostgresContainer
from testcontainers.redis import RedisContainer

from tests.support.jwt import TokenFactory

BACKEND_ROOT = Path(__file__).resolve().parent.parent


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Tag tests by directory so `-m unit` / `-m integration` work without boilerplate."""
    for item in items:
        path = str(item.fspath)
        if "/integration/" in path:
            item.add_marker(pytest.mark.integration)
        elif "/unit/" in path:
            item.add_marker(pytest.mark.unit)


# --- JWT signing (in-memory, no infrastructure) ---


@pytest.fixture(scope="session")
def token_factory() -> TokenFactory:
    return TokenFactory()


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


@pytest.fixture(scope="session")
def minio_endpoint() -> Iterator[str]:
    container = (
        DockerContainer("minio/minio:latest")
        .with_env("MINIO_ROOT_USER", "minio")
        .with_env("MINIO_ROOT_PASSWORD", "minio12345")
        .with_command("server /data")
        .with_exposed_ports(9000)
    )
    with container:
        endpoint = (
            f"http://{container.get_container_host_ip()}:"
            f"{container.get_exposed_port(9000)}"
        )
        probe = build_s3_client(
            endpoint_url=endpoint,
            region=get_settings().storage_region,
            access_key="minio",
            secret_key="minio12345",
        )
        last_exc: Exception | None = None
        for _ in range(40):
            try:
                probe.list_buckets()
                break
            except Exception as exc:  # noqa: BLE001 - readiness poll
                last_exc = exc
                time.sleep(0.5)
        else:
            raise RuntimeError(f"MinIO did not become ready: {last_exc}")
        yield endpoint


@pytest.fixture(scope="session")
def _migrated_db(postgres_url: str) -> Iterator[None]:
    """Run the real Alembic migration chain once against the container (LLD §13).

    Sync fixture on purpose: alembic drives its own event loop, so it must not
    run inside a test's running loop.
    """
    os.environ["ALEMBIC_DATABASE_URL"] = postgres_url
    try:
        command.upgrade(Config(str(BACKEND_ROOT / "alembic.ini")), "head")
        yield
    finally:
        os.environ.pop("ALEMBIC_DATABASE_URL", None)


# --- Per-test database (schema migrated once, data truncated each test) ---


@pytest.fixture
async def db_engine(_migrated_db: None, postgres_url: str) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(postgres_url, poolclass=NullPool)
    async with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            await conn.execute(text(f'TRUNCATE TABLE "{table.name}" RESTART IDENTITY CASCADE'))
    yield engine
    await engine.dispose()


@pytest.fixture
async def client(
    db_engine: AsyncEngine,
    redis_url: str,
    minio_endpoint: str,
    token_factory: TokenFactory,
) -> AsyncIterator[AsyncClient]:
    """API client with DB, Redis, storage, and the JWT verifier as test doubles."""
    session_factory = async_sessionmaker(db_engine, expire_on_commit=False)
    test_redis: Redis = Redis.from_url(redis_url, decode_responses=True)

    settings = get_settings()
    storage = S3Storage(
        build_s3_client(
            endpoint_url=minio_endpoint,
            region=settings.storage_region,
            access_key="minio",
            secret_key="minio12345",
        )
    )
    await storage.ensure_bucket(bucket=settings.storage_bucket)

    async def _override_session() -> AsyncIterator[object]:
        async with session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    async def _override_redis() -> Redis:
        return test_redis

    app.dependency_overrides[get_session] = _override_session
    app.dependency_overrides[get_redis] = _override_redis
    app.dependency_overrides[get_jwt_verifier] = lambda: token_factory.verifier
    app.dependency_overrides[get_storage] = lambda: storage

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            yield ac
    finally:
        await test_redis.aclose()
        app.dependency_overrides.clear()
