"""Aggregates every versioned API router under ``settings.api_prefix``."""

from fastapi import APIRouter

from app.ai.router import router as ai_router
from app.api.health import router as health_router
from app.api.node_types import router as node_types_router
from app.api_keys.router import router as api_keys_router
from app.audit.router import router as audit_router
from app.auth.router import router as auth_router
from app.deployments.router import public_router as public_deployments_router
from app.deployments.router import router as deployments_router
from app.deployments.share_router import router as share_router
from app.evaluations.router import router as evaluations_router
from app.flows.router import router as flows_router
from app.flows.templates.router import router as flow_templates_router
from app.knowledge_bases.router import router as knowledge_bases_router
from app.knowledge_bases.sources_router import router as sources_router
from app.mcp.router import router as mcp_servers_router
from app.mcp.server_router import router as mcp_server_router
from app.monitoring.router import router as monitoring_router
from app.pipelines.router import router as pipelines_router
from app.playground.router import router as playground_router
from app.projects.router import router as projects_router
from app.providers.router import router as providers_router
from app.public_chat.owner_router import router as conversations_router
from app.public_chat.public_router import router as public_chat_router
from app.runs.router import router as runs_router
from app.secrets.llm_keys_router import router as llm_keys_router
from app.secrets.router import router as secrets_router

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
api_router.include_router(secrets_router)
# Agent 2 (v0.2): API keys, deployments, MCP
api_router.include_router(api_keys_router)
api_router.include_router(deployments_router)
api_router.include_router(public_deployments_router)
api_router.include_router(mcp_servers_router)
api_router.include_router(mcp_server_router)
# Agent 1 (v0.2): flow templates
api_router.include_router(flow_templates_router)
api_router.include_router(llm_keys_router)
# v0.3: code pipelines (LangGraph) and AI builder
api_router.include_router(pipelines_router)
api_router.include_router(ai_router)
# v0.4: monitoring
api_router.include_router(monitoring_router)
# v0.4: evaluation studio
api_router.include_router(evaluations_router)
# v0.5: audit log
api_router.include_router(audit_router)
# v0.5: website sources, share settings, public chat, conversations
api_router.include_router(sources_router)
api_router.include_router(share_router)
api_router.include_router(public_chat_router)
api_router.include_router(conversations_router)
