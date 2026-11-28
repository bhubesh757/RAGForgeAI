"""Liveness and readiness probes (mounted at the root and under the API prefix)."""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import DbSession
from app.api.errors import error_response

router = APIRouter(tags=["health"])

_CHECK_OK = "ok"
_CHECK_ERROR = "error"
_CHECK_MISSING = "missing"
_PGVECTOR_EXTENSION = "vector"


class HealthResponse(BaseModel):
    """Liveness response."""

    status: str


class ReadyResponse(BaseModel):
    """Readiness response with per-dependency check results."""

    status: str
    checks: dict[str, str]


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """Liveness: the process is up (no dependency checks)."""
    return HealthResponse(status="ok")


@router.get("/ready", response_model=ReadyResponse, responses={503: {}})
async def ready(request: Request, session: DbSession) -> ReadyResponse | JSONResponse:
    """Readiness: the database is reachable and the pgvector extension is installed."""
    checks = {"database": _CHECK_ERROR, "pgvector": _CHECK_ERROR}
    try:
        await session.execute(text("SELECT 1"))
        checks["database"] = _CHECK_OK
        installed = await session.scalar(
            text("SELECT count(*) FROM pg_extension WHERE extname = :name"),
            {"name": _PGVECTOR_EXTENSION},
        )
        checks["pgvector"] = _CHECK_OK if installed else _CHECK_MISSING
    except (SQLAlchemyError, OSError, TimeoutError):
        await session.rollback()
    if all(value == _CHECK_OK for value in checks.values()):
        return ReadyResponse(status="ready", checks=checks)
    return error_response(
        request, 503, "not_ready", "Service dependencies are not ready", {"checks": checks}
    )
