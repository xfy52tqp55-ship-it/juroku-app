"""Unit tier: username validation rules on the UserUpdate schema."""
from __future__ import annotations

import pytest
from app.modules.users.schemas import UserUpdate
from pydantic import ValidationError


@pytest.mark.parametrize("value", ["ada", "ada_lovelace", "user_123", "abc"])
def test_valid_usernames_accepted(value: str) -> None:
    assert UserUpdate(username=value).username == value


@pytest.mark.parametrize(
    "value",
    [
        "ab",  # too short
        "a" * 21,  # too long
        "Ada",  # uppercase
        "ada lovelace",  # space
        "ada-lovelace",  # hyphen
        "adá",  # non-ascii
        "user!",  # symbol
    ],
)
def test_invalid_usernames_rejected(value: str) -> None:
    with pytest.raises(ValidationError):
        UserUpdate(username=value)
