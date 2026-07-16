"""FastAPI application factory: mounts middleware and routers."""
from __future__ import annotations

from fastapi import FastAPI

from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.modules.health.router import router as health_router
from app.modules.users.router import router as users_router


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(debug=settings.debug)

    app = FastAPI(
        title="Juroku Core System",
        version="0.1.0",
        docs_url="/docs",
        openapi_url="/openapi.json",
    )

    app.add_middleware(RequestContextMiddleware)
    register_error_handlers(app)

    # Health lives at the root for orchestrator checks.
    app.include_router(health_router)
    # Feature modules mount under /api/v1.
    app.include_router(users_router, prefix=settings.api_v1_prefix)

    return app


app = create_app()
