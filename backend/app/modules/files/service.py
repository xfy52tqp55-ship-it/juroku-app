"""Business logic for file uploads. Pure validation split out for unit tests."""
from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.storage import ObjectMeta, Storage
from app.modules.files.models import File


def validate_upload_request(
    *,
    mime_type: str,
    size_bytes: int,
    allowed_mime_types: Sequence[str],
    max_size_bytes: int,
) -> None:
    """Enforce type/size caps before issuing a presigned URL. Pure — unit-testable."""
    if size_bytes > max_size_bytes:
        raise AppError(
            status_code=413,
            code="file_too_large",
            message="File exceeds the maximum allowed size",
            details={"max_size_bytes": max_size_bytes},
        )
    if mime_type not in allowed_mime_types:
        raise AppError(
            status_code=415,
            code="unsupported_media_type",
            message="File type is not allowed",
            details={"mime_type": mime_type},
        )


def check_uploaded_object(
    meta: ObjectMeta | None, *, expected_size: int | None, expected_mime: str
) -> None:
    """Validate the object R2 actually received against what was declared. Pure.

    Raises 409 if nothing was uploaded (retryable, leaves the row pending);
    raises 422 on a size/type mismatch (the caller marks the row failed).
    """
    if meta is None:
        raise AppError(
            status_code=409, code="upload_not_found", message="No uploaded object found"
        )
    if expected_size is not None and meta.size_bytes != expected_size:
        raise AppError(
            status_code=422,
            code="file_validation_failed",
            message="Uploaded size does not match",
        )
    if meta.content_type is not None and meta.content_type != expected_mime:
        raise AppError(
            status_code=422,
            code="file_validation_failed",
            message="Uploaded content type does not match",
        )


class FileService:
    def __init__(self, session: AsyncSession, storage: Storage) -> None:
        self.session = session
        self.storage = storage

    async def create_pending(
        self,
        *,
        owner_id: UUID,
        bucket: str,
        mime_type: str,
        size_bytes: int,
        allowed_mime_types: Sequence[str],
        max_size_bytes: int,
        presign_ttl: int,
    ) -> tuple[File, str]:
        validate_upload_request(
            mime_type=mime_type,
            size_bytes=size_bytes,
            allowed_mime_types=allowed_mime_types,
            max_size_bytes=max_size_bytes,
        )
        file_id = uuid7()
        key = f"uploads/{owner_id}/{file_id}"
        file = File(
            id=file_id,
            owner_id=owner_id,
            bucket=bucket,
            key=key,
            mime_type=mime_type,
            size_bytes=size_bytes,
            status="pending",
        )
        self.session.add(file)
        await self.session.flush()

        upload_url = self.storage.presign_put(
            bucket=bucket, key=key, content_type=mime_type, expires_in=presign_ttl
        )
        return file, upload_url

    async def confirm(self, *, file_id: UUID, owner_id: UUID) -> File:
        file = await self.session.get(File, file_id)
        # 404 (not 403) when missing or not the owner's — never leak existence.
        if file is None or file.owner_id != owner_id:
            raise AppError(status_code=404, code="not_found", message="File not found")

        meta = await self.storage.head_object(bucket=file.bucket, key=file.key)
        try:
            check_uploaded_object(
                meta, expected_size=file.size_bytes, expected_mime=file.mime_type
            )
        except AppError as exc:
            if exc.code == "file_validation_failed":
                file.status = "failed"
                await self.session.flush()
            raise

        file.status = "ready"
        await self.session.flush()
        return file
