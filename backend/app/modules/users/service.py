"""Business logic for users. The only public surface of the module."""
from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.users.models import User


def authorize_user(user: User) -> None:
    """Reject banned or soft-deleted accounts. Pure — unit-testable without a DB."""
    if user.deleted_at is not None:
        raise AppError(
            status_code=403, code="account_deleted", message="Account has been deleted"
        )
    if user.status == "banned":
        raise AppError(status_code=403, code="account_banned", message="Account is banned")


class UserService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, user_id: UUID) -> User | None:
        return await self.session.get(User, user_id)

    async def get_or_create(self, *, user_id: UUID, email: str) -> User:
        """JIT-provision the user row on first authenticated request.

        SELECT-first so the common case (row already exists) never writes and
        never takes an insert lock. The INSERT ... ON CONFLICT DO NOTHING only
        runs on genuine first provisioning and stays race-safe.
        """
        user = await self.session.get(User, user_id)
        if user is not None:
            return user

        stmt = (
            pg_insert(User)
            .values(id=user_id, email=email, status="active")
            .on_conflict_do_nothing(index_elements=[User.id])
        )
        await self.session.execute(stmt)
        user = await self.session.get(User, user_id)
        if user is None:  # pragma: no cover - insert guarantees the row exists
            raise AppError(
                status_code=500, code="internal_error", message="User provisioning failed"
            )
        return user

    async def update_profile(
        self,
        user: User,
        *,
        username: str | None = None,
        display_name: str | None = None,
    ) -> User:
        if username is not None and username != user.username:
            await self._assert_username_available(username, exclude_id=user.id)
            user.username = username
        if display_name is not None:
            user.display_name = display_name
        await self.session.flush()
        return user

    async def _assert_username_available(self, username: str, *, exclude_id: UUID) -> None:
        # citext column => this comparison is case-insensitive. The DB unique
        # constraint is the ultimate guard; this gives a clean 409 instead.
        stmt = select(User.id).where(User.username == username, User.id != exclude_id)
        if (await self.session.execute(stmt)).first() is not None:
            raise AppError(
                status_code=409, code="username_taken", message="That username is taken"
            )

    async def soft_delete(self, user: User) -> None:
        user.deleted_at = datetime.now(UTC)
        await self.session.flush()
        # TODO(Step 4): enqueue cleanup task (purge files, hard-delete after 30d).
