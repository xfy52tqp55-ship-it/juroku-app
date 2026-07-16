"""Application settings, loaded from environment variables only."""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import PostgresDsn, RedisDsn
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: Literal["local", "staging", "prod"] = "local"
    debug: bool = False

    # Postgres — async driver.
    database_url: PostgresDsn = PostgresDsn(
        "postgresql+asyncpg://juroku:juroku@localhost:5432/juroku"
    )
    # Redis — cache, rate limiting, idempotency, Celery broker.
    redis_url: RedisDsn = RedisDsn("redis://localhost:6379/0")

    api_v1_prefix: str = "/api/v1"


@lru_cache
def get_settings() -> Settings:
    return Settings()
