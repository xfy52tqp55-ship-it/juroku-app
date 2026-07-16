"""Business logic for users. The only public surface of the module."""
from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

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

        Race-safe: concurrent first requests both resolve to the same row via
        INSERT ... ON CONFLICT DO NOTHING.
        """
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

    async def update_profile(self, user: User, *, display_name: str | None) -> User:
        if display_name is not None:
            user.display_name = display_name
        await self.session.flush()
        return user

    async def soft_delete(self, user: User) -> None:
        user.deleted_at = datetime.now(UTC)
        await self.session.flush()
        # TODO(Step 4): enqueue cleanup task (purge files, hard-delete after 30d).
