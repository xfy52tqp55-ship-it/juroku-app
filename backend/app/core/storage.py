"""Object storage behind a narrow interface.

S3-compatible (Cloudflare R2 in prod, MinIO locally). Kept behind a Protocol so
unit tests substitute an in-memory fake — the payoff the LLD asks for.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Protocol

import boto3
from botocore.config import Config as BotoConfig
from botocore.exceptions import ClientError

from app.core.config import get_settings

_NOT_FOUND_CODES = {"404", "NoSuchKey", "NotFound"}


@dataclass(frozen=True)
class ObjectMeta:
    size_bytes: int
    content_type: str | None


class Storage(Protocol):
    def presign_put(
        self, *, bucket: str, key: str, content_type: str, expires_in: int
    ) -> str: ...

    def presign_get(self, *, bucket: str, key: str, expires_in: int) -> str: ...

    async def head_object(self, *, bucket: str, key: str) -> ObjectMeta | None: ...

    async def ensure_bucket(self, *, bucket: str) -> None: ...


class S3Storage:
    """Storage backed by a boto3 S3 client.

    Presigning is a local signing operation (no I/O); network calls (HEAD,
    bucket create) are offloaded with ``asyncio.to_thread`` so they never block
    the event loop.
    """

    def __init__(self, client: Any) -> None:
        self._client = client

    def presign_put(self, *, bucket: str, key: str, content_type: str, expires_in: int) -> str:
        return str(
            self._client.generate_presigned_url(
                "put_object",
                Params={"Bucket": bucket, "Key": key, "ContentType": content_type},
                ExpiresIn=expires_in,
            )
        )

    def presign_get(self, *, bucket: str, key: str, expires_in: int) -> str:
        return str(
            self._client.generate_presigned_url(
                "get_object",
                Params={"Bucket": bucket, "Key": key},
                ExpiresIn=expires_in,
            )
        )

    async def head_object(self, *, bucket: str, key: str) -> ObjectMeta | None:
        def _head() -> ObjectMeta | None:
            try:
                resp = self._client.head_object(Bucket=bucket, Key=key)
            except ClientError as exc:
                if exc.response.get("Error", {}).get("Code") in _NOT_FOUND_CODES:
                    return None
                raise
            return ObjectMeta(
                size_bytes=int(resp["ContentLength"]),
                content_type=resp.get("ContentType"),
            )

        return await asyncio.to_thread(_head)

    async def ensure_bucket(self, *, bucket: str) -> None:
        def _ensure() -> None:
            try:
                self._client.head_bucket(Bucket=bucket)
            except ClientError:
                self._client.create_bucket(Bucket=bucket)

        await asyncio.to_thread(_ensure)


def build_s3_client(
    *,
    endpoint_url: str | None,
    region: str,
    access_key: str,
    secret_key: str,
) -> Any:
    return boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        region_name=region,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        # path-style addressing is required for MinIO and works for R2.
        config=BotoConfig(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


@lru_cache
def get_storage() -> Storage:
    """FastAPI dependency: the app-wide storage client. Overridden in tests."""
    settings = get_settings()
    client = build_s3_client(
        endpoint_url=settings.storage_endpoint_url,
        region=settings.storage_region,
        access_key=settings.storage_access_key,
        secret_key=settings.storage_secret_key,
    )
    return S3Storage(client)
