"""Read-only project resource lookups shared by the generators and the Copilot.

Only identifiers, names and descriptions are read — never secret values.
"""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    CodePipeline,
    Deployment,
    Flow,
    KnowledgeBase,
    McpServer,
    ProjectSecret,
)

DESCRIPTION_PREVIEW_CHARS = 200


async def knowledge_bases(session: AsyncSession, project_id: uuid.UUID) -> list[KnowledgeBase]:
    """Knowledge bases of the project, by name."""
    rows = await session.scalars(
        select(KnowledgeBase)
        .where(KnowledgeBase.project_id == project_id)
        .order_by(KnowledgeBase.name, KnowledgeBase.id)
    )
    return list(rows)


async def pipelines(session: AsyncSession, project_id: uuid.UUID) -> list[CodePipeline]:
    """Saved code pipelines of the project, by name."""
    rows = await session.scalars(
        select(CodePipeline)
        .where(CodePipeline.project_id == project_id)
        .order_by(CodePipeline.name, CodePipeline.id)
    )
    return list(rows)


async def mcp_servers(session: AsyncSession, project_id: uuid.UUID) -> list[McpServer]:
    """Registered MCP servers of the project, by name."""
    rows = await session.scalars(
        select(McpServer).where(McpServer.project_id == project_id).order_by(McpServer.name)
    )
    return list(rows)


async def flows(session: AsyncSession, project_id: uuid.UUID) -> list[Flow]:
    """Flows of the project, most recently updated first."""
    rows = await session.scalars(
        select(Flow).where(Flow.project_id == project_id).order_by(Flow.updated_at.desc(), Flow.id)
    )
    return list(rows)


async def secret_names(session: AsyncSession, project_id: uuid.UUID) -> list[str]:
    """Names of the project's secrets (values are never loaded)."""
    rows = await session.scalars(
        select(ProjectSecret.name)
        .where(ProjectSecret.project_id == project_id)
        .order_by(ProjectSecret.name)
    )
    return list(rows)


def _preview(text: str) -> str:
    return (
        text if len(text) <= DESCRIPTION_PREVIEW_CHARS else text[:DESCRIPTION_PREVIEW_CHARS] + "…"
    )


async def project_overview(session: AsyncSession, project_id: uuid.UUID) -> dict[str, Any]:
    """Everything the Copilot may know about the project (secret names only)."""
    deployments = await session.scalars(
        select(Deployment).where(Deployment.project_id == project_id).order_by(Deployment.name)
    )
    return {
        "knowledge_bases": [
            {"id": str(kb.id), "name": kb.name, "description": _preview(kb.description)}
            for kb in await knowledge_bases(session, project_id)
        ],
        "flows": [
            {
                "id": str(flow.id),
                "name": flow.name,
                "description": _preview(flow.description),
                "latest_version": flow.latest_version,
            }
            for flow in await flows(session, project_id)
        ],
        "pipelines": [
            {
                "id": str(pipeline.id),
                "name": pipeline.name,
                "knowledge_base_id": (
                    str(pipeline.knowledge_base_id) if pipeline.knowledge_base_id else None
                ),
            }
            for pipeline in await pipelines(session, project_id)
        ],
        "deployments": [
            {
                "id": str(deployment.id),
                "name": deployment.name,
                "flow_id": str(deployment.flow_id),
                "slug": deployment.slug,
                "status": str(deployment.status),
            }
            for deployment in deployments
        ],
        "mcp_servers": [
            {"id": str(server.id), "name": server.name}
            for server in await mcp_servers(session, project_id)
        ],
        "secret_names": await secret_names(session, project_id),
    }
