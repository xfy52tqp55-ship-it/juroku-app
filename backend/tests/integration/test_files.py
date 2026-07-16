"""Integration tier: full presign -> upload -> confirm against real MinIO."""
from __future__ import annotations

import uuid

import httpx
from httpx import AsyncClient

from tests.support.jwt import TokenFactory


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _make_user(client: AsyncClient, token: str) -> None:
    # A file's owner_id FK requires the user row to exist first.
    await client.get("/api/v1/me", headers=_auth(token))


async def _upload(url: str, data: bytes, content_type: str) -> int:
    # Bytes go straight to MinIO via the presigned URL — never through the API.
    async with httpx.AsyncClient() as raw:
        resp = await raw.put(url, content=data, headers={"Content-Type": content_type})
    return resp.status_code


async def test_presign_requires_auth(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/v1/files/presign",
        json={"filename": "a.png", "mime_type": "image/png", "size_bytes": 10},
    )
    assert resp.status_code == 401


async def test_presign_rejects_unsupported_type(
    client: AsyncClient, token_factory: TokenFactory
) -> None:
    token = token_factory.mint(sub=str(uuid.uuid4()), email="t@example.com")
    await _make_user(client, token)
    resp = await client.post(
        "/api/v1/files/presign",
        headers=_auth(token),
        json={"filename": "x.exe", "mime_type": "application/x-msdownload", "size_bytes": 10},
    )
    assert resp.status_code == 415


async def test_presign_upload_confirm_happy_path(
    client: AsyncClient, token_factory: TokenFactory
) -> None:
    token = token_factory.mint(sub=str(uuid.uuid4()), email="happy@example.com")
    await _make_user(client, token)
    data = b"\x89PNG\r\n\x1a\n fake png bytes"

    presign = await client.post(
        "/api/v1/files/presign",
        headers=_auth(token),
        json={"filename": "a.png", "mime_type": "image/png", "size_bytes": len(data)},
    )
    assert presign.status_code == 200
    file_id = presign.json()["file_id"]
    upload_url = presign.json()["upload_url"]

    assert await _upload(upload_url, data, "image/png") == 200

    confirm = await client.post(f"/api/v1/files/{file_id}/confirm", headers=_auth(token))
    assert confirm.status_code == 200
    assert confirm.json()["status"] == "ready"


async def test_confirm_foreign_file_is_404(
    client: AsyncClient, token_factory: TokenFactory
) -> None:
    owner = token_factory.mint(sub=str(uuid.uuid4()), email="owner@example.com")
    other = token_factory.mint(sub=str(uuid.uuid4()), email="other@example.com")
    await _make_user(client, owner)
    await _make_user(client, other)

    presign = await client.post(
        "/api/v1/files/presign",
        headers=_auth(owner),
        json={"filename": "a.png", "mime_type": "image/png", "size_bytes": 10},
    )
    file_id = presign.json()["file_id"]

    # A non-owner gets 404 (not 403) — existence is never leaked.
    resp = await client.post(f"/api/v1/files/{file_id}/confirm", headers=_auth(other))
    assert resp.status_code == 404


async def test_confirm_size_mismatch_marks_failed(
    client: AsyncClient, token_factory: TokenFactory
) -> None:
    token = token_factory.mint(sub=str(uuid.uuid4()), email="mismatch@example.com")
    await _make_user(client, token)

    presign = await client.post(
        "/api/v1/files/presign",
        headers=_auth(token),
        json={"filename": "a.png", "mime_type": "image/png", "size_bytes": 1000},
    )
    file_id = presign.json()["file_id"]
    upload_url = presign.json()["upload_url"]

    # Upload fewer bytes than declared.
    assert await _upload(upload_url, b"short", "image/png") == 200

    resp = await client.post(f"/api/v1/files/{file_id}/confirm", headers=_auth(token))
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "file_validation_failed"
