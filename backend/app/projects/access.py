"""Tenant-scoped project access check used by every project-scoped route."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.db.models import Project, User


async def get_accessible_project(
    session: AsyncSession, project_id: uuid.UUID, user: User
) -> Project:
    """Load a project visible to ``user``'s organization or raise NotFoundError (404)."""
    project = await session.scalar(
        select(Project).where(
            Project.id == project_id, Project.organization_id == user.organization_id
        )
    )
    if project is None:
        raise NotFoundError("Project not found")
    return project
