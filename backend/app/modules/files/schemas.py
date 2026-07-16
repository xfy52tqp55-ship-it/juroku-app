"""Pydantic DTOs for the files module."""
from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class PresignRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    mime_type: str = Field(min_length=1, max_length=255)
    size_bytes: int = Field(gt=0)


class PresignResponse(BaseModel):
    file_id: UUID
    upload_url: str


class FileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    mime_type: str
    size_bytes: int | None
    status: str
