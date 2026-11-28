"""Aggregates every versioned API router under ``settings.api_prefix``."""

from fastapi import APIRouter

from app.api.health import router as health_router
from app.api.node_types import router as node_types_router
from app.auth.router import router as auth_router
from app.flows.router import router as flows_router
from app.knowledge_bases.router import router as knowledge_bases_router
from app.playground.router import router as playground_router
from app.projects.router import router as projects_router
from app.providers.router import router as providers_router
from app.runs.router import router as runs_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(projects_router)
api_router.include_router(node_types_router)
api_router.include_router(flows_router)
api_router.include_router(runs_router)
api_router.include_router(playground_router)
api_router.include_router(knowledge_bases_router)
api_router.include_router(providers_router)
