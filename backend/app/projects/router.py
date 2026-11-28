"""Project HTTP routes."""

import uuid

from fastapi import APIRouter, Response, status

from app.api.deps import AppSettings, DbSession
from app.auth.dependencies import CurrentUser
from app.projects import service
from app.projects.access import get_accessible_project
from app.projects.schemas import (
    ProjectCreate,
    ProjectList,
    ProjectOut,
    ProjectOverview,
    ProjectUpdate,
)

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("", response_model=ProjectList)
async def list_projects(session: DbSession, user: CurrentUser) -> ProjectList:
    """List projects visible to the caller."""
    projects = await service.list_projects(session, user)
    return ProjectList(items=[ProjectOut.model_validate(p) for p in projects])


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
async def create_project(body: ProjectCreate, session: DbSession, user: CurrentUser) -> ProjectOut:
    """Create a project."""
    project = await service.create_project(session, user, body)
    await session.commit()
    return ProjectOut.model_validate(project)


@router.get("/{project_id}", response_model=ProjectOut)
async def get_project(project_id: uuid.UUID, session: DbSession, user: CurrentUser) -> ProjectOut:
    """Get one project."""
    return ProjectOut.model_validate(await get_accessible_project(session, project_id, user))


@router.patch("/{project_id}", response_model=ProjectOut)
async def update_project(
    project_id: uuid.UUID, body: ProjectUpdate, session: DbSession, user: CurrentUser
) -> ProjectOut:
    """Update a project's name/description."""
    project = await service.update_project(session, user, project_id, body)
    await session.commit()
    return ProjectOut.model_validate(project)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    project_id: uuid.UUID, session: DbSession, user: CurrentUser, settings: AppSettings
) -> Response:
    """Delete a project and everything in it, including stored files."""
    await service.delete_project(session, user, project_id, settings)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{project_id}/overview", response_model=ProjectOverview)
async def project_overview(
    project_id: uuid.UUID, session: DbSession, user: CurrentUser, settings: AppSettings
) -> ProjectOverview:
    """Counts and recent runs for the project dashboard."""
    return await service.get_overview(session, user, project_id, settings)
