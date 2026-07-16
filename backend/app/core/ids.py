"""UUID v7 generation (RFC 9562) — time-ordered PKs for index locality.

Python 3.12's stdlib has no uuid7; this is a minimal, spec-correct generator.
"""
from __future__ import annotations

import os
import time
import uuid


def uuid7() -> uuid.UUID:
    """Return a UUIDv7: 48-bit ms timestamp, 4-bit version, 74 bits of randomness."""
    unix_ts_ms = int(time.time() * 1000)
    value = bytearray(unix_ts_ms.to_bytes(6, "big") + os.urandom(10))
    value[6] = (value[6] & 0x0F) | 0x70  # version 7
    value[8] = (value[8] & 0x3F) | 0x80  # RFC 4122 variant
    return uuid.UUID(bytes=bytes(value))
