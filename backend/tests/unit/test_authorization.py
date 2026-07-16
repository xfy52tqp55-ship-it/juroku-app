"""Unit tier: account-status authorization, pure function over in-memory rows."""
from __future__ import annotations

from datetime import UTC, datetime

import pytest
from app.core.errors import AppError
from app.modules.users.models import User
from app.modules.users.service import authorize_user


def test_active_user_allowed() -> None:
    authorize_user(User(status="active", deleted_at=None))  # does not raise


def test_banned_user_forbidden() -> None:
    with pytest.raises(AppError) as exc:
        authorize_user(User(status="banned", deleted_at=None))
    assert exc.value.status_code == 403
    assert exc.value.code == "account_banned"


def test_deleted_user_forbidden() -> None:
    with pytest.raises(AppError) as exc:
        authorize_user(User(status="active", deleted_at=datetime.now(UTC)))
    assert exc.value.status_code == 403
    assert exc.value.code == "account_deleted"
