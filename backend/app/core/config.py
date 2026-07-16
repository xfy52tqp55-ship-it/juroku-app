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

    # Supabase JWT verification. Empty locally; set per-project on staging/prod.
    # jwks_url -> https://<project>.supabase.co/auth/v1/.well-known/jwks.json
    # issuer   -> https://<project>.supabase.co/auth/v1
    supabase_jwks_url: str | None = None
    # Supabase's default local/legacy signing is HS256 with a shared secret;
    # cloud projects can instead expose asymmetric keys via supabase_jwks_url.
    supabase_jwt_secret: str | None = None
    supabase_issuer: str | None = None
    supabase_audience: str = "authenticated"
    supabase_jwt_algorithms: tuple[str, ...] = ("RS256", "ES256")

    # Browser origins allowed to call the API (the frontend dev server).
    cors_origins: tuple[str, ...] = ("http://localhost:3000",)

    # Object storage (S3-compatible: Cloudflare R2 in prod, MinIO locally).
    # endpoint None -> real AWS; set it for R2/MinIO.
    storage_endpoint_url: str | None = "http://localhost:9000"
    storage_region: str = "auto"
    storage_access_key: str = "minio"
    storage_secret_key: str = "minio12345"
    storage_bucket: str = "juroku"
    storage_presign_ttl_seconds: int = 900  # 15 minutes
    file_max_size_bytes: int = 25 * 1024 * 1024  # 25 MB
    file_allowed_mime_types: tuple[str, ...] = (
        "image/png",
        "image/jpeg",
        "image/webp",
        "image/gif",
        "application/pdf",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
