"""FastAPI application factory: mounts middleware and routers."""
from __future__ import annotations

from fastapi import FastAPI

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.modules.health.router import router as health_router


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

    # Health lives at the root for orchestrator checks;
    # feature modules will mount under settings.api_v1_prefix.
    app.include_router(health_router)

    return app


app = create_app()
