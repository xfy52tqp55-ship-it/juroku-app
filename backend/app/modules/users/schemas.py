"""Pydantic DTOs for the users module."""
from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

# 3–20 chars, lowercase letters / digits / underscore.
USERNAME_PATTERN = r"^[a-z0-9_]{3,20}$"


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    username: str | None
    display_name: str | None
    status: str


class UserUpdate(BaseModel):
    username: str | None = Field(default=None, pattern=USERNAME_PATTERN)
    display_name: str | None = Field(default=None, max_length=120)


class CurrentUser(BaseModel):
    """Typed identity returned by the auth dependency (not an ORM row)."""

    id: UUID
    email: str
    username: str | None = None
    display_name: str | None = None
    status: str
    is_admin: bool = False
