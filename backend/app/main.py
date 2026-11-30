"""FastAPI application factory (``uvicorn app.main:app``)."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.errors import register_exception_handlers
from app.api.health import router as health_router
from app.api.router import api_router
from app.core.config import get_settings
from app.nodes.registry import get_node_registry
from app.observability.logging import configure_logging
from app.observability.middleware import REQUEST_ID_HEADER, RequestIdMiddleware


def create_app() -> FastAPI:
    """Build the API application: logging, middleware, error handlers and routers."""
    settings = get_settings()
    configure_logging(settings)
    get_node_registry()  # fail fast on duplicate/invalid node registrations
    app = FastAPI(title=f"{settings.app_name} API", version="0.3.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", REQUEST_ID_HEADER, "Last-Event-ID"],
        expose_headers=[REQUEST_ID_HEADER],
    )
    app.add_middleware(RequestIdMiddleware)
    register_exception_handlers(app)
    app.include_router(health_router)
    app.include_router(api_router, prefix=settings.api_prefix)
    return app


app = create_app()
