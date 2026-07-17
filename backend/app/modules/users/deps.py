"""Authenticated-user dependency: verify JWT, JIT-provision, authorize."""
from __future__ import annotations

from uuid import UUID

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials
from jwt import InvalidTokenError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.errors import AppError
from app.core.security import JwtVerifier, bearer_scheme, get_jwt_verifier
from app.modules.users.schemas import CurrentUser
from app.modules.users.service import UserService, authorize_user


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    verifier: JwtVerifier = Depends(get_jwt_verifier),
    session: AsyncSession = Depends(get_session),
) -> CurrentUser:
    if credentials is None:
        raise AppError(status_code=401, code="unauthorized", message="Missing bearer token")

    try:
        claims = verifier.verify(credentials.credentials)
    except InvalidTokenError as exc:
        raise AppError(status_code=401, code="unauthorized", message="Invalid token") from exc

    try:
        user_id = UUID(str(claims["sub"]))
    except (KeyError, ValueError) as exc:
        raise AppError(
            status_code=401, code="unauthorized", message="Invalid token subject"
        ) from exc

    email = claims.get("email")
    if not email:
        raise AppError(
            status_code=401, code="unauthorized", message="Token is missing an email claim"
        )

    user = await UserService(session).get_or_create(user_id=user_id, email=str(email))
    authorize_user(user)

    return CurrentUser(
        id=user.id,
        email=user.email,
        username=user.username,
        display_name=user.display_name,
        status=user.status,
        is_admin=bool(claims.get("is_admin", False)),
    )
