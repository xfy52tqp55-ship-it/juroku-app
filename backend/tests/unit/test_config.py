"""Unit tier: settings resolve with sane defaults, no infrastructure touched."""
from __future__ import annotations

from app.core.config import Settings


def test_settings_defaults() -> None:
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    assert settings.environment == "local"
    assert settings.api_v1_prefix == "/api/v1"
    assert str(settings.database_url).startswith("postgresql+asyncpg://")
    assert str(settings.redis_url).startswith("redis://")
