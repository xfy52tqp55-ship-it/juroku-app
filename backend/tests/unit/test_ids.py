"""Unit tier: UUID v7 generator bit layout and time ordering."""
from __future__ import annotations

import time

from app.core.ids import uuid7


def test_uuid7_version_and_variant() -> None:
    u = uuid7()
    assert u.version == 7
    assert (u.int >> 62) & 0b11 == 0b10  # RFC 4122 variant


def test_uuid7_is_time_ordered() -> None:
    a = int.from_bytes(uuid7().bytes[:6], "big")
    time.sleep(0.002)
    b = int.from_bytes(uuid7().bytes[:6], "big")
    assert b >= a


def test_uuid7_values_are_unique() -> None:
    assert len({uuid7() for _ in range(1000)}) == 1000
