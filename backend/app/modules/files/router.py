"""HTTP surface for file uploads: presign and confirm."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.db import get_session
from app.core.storage import Storage, get_storage
from app.modules.files.schemas import FileRead, PresignRequest, PresignResponse
from app.modules.files.service import FileService
from app.modules.users.deps import get_current_user
from app.modules.users.schemas import CurrentUser

router = APIRouter(prefix="/files", tags=["files"])


@router.post("/presign", response_model=PresignResponse)
async def presign_upload(
    payload: PresignRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    storage: Storage = Depends(get_storage),
    settings: Settings = Depends(get_settings),
) -> PresignResponse:
    service = FileService(session, storage)
    file, upload_url = await service.create_pending(
        owner_id=current_user.id,
        bucket=settings.storage_bucket,
        mime_type=payload.mime_type,
        size_bytes=payload.size_bytes,
        allowed_mime_types=settings.file_allowed_mime_types,
        max_size_bytes=settings.file_max_size_bytes,
        presign_ttl=settings.storage_presign_ttl_seconds,
    )
    return PresignResponse(file_id=file.id, upload_url=upload_url)


@router.post("/{file_id}/confirm", response_model=FileRead)
async def confirm_upload(
    file_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    storage: Storage = Depends(get_storage),
) -> FileRead:
    service = FileService(session, storage)
    file = await service.confirm(file_id=file_id, owner_id=current_user.id)
    return FileRead.model_validate(file)
