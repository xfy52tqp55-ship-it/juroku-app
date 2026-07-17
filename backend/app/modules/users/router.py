"""HTTP surface for the current user: /me."""
from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import Response

from app.core.db import get_session
from app.core.errors import AppError
from app.modules.users.deps import get_current_user
from app.modules.users.schemas import CurrentUser, UserRead, UserUpdate
from app.modules.users.service import UserService

router = APIRouter(tags=["users"])


@router.get("/me", response_model=UserRead)
async def read_me(current_user: CurrentUser = Depends(get_current_user)) -> UserRead:
    return UserRead(
        id=current_user.id,
        email=current_user.email,
        username=current_user.username,
        display_name=current_user.display_name,
        status=current_user.status,
    )


@router.patch("/me", response_model=UserRead)
async def update_me(
    payload: UserUpdate,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> UserRead:
    service = UserService(session)
    user = await service.get(current_user.id)
    if user is None:  # pragma: no cover - just authenticated
        raise AppError(status_code=404, code="not_found", message="User not found")
    user = await service.update_profile(
        user, username=payload.username, display_name=payload.display_name
    )
    return UserRead.model_validate(user)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
async def delete_me(
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Response:
    service = UserService(session)
    user = await service.get(current_user.id)
    if user is not None:
        await service.soft_delete(user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
