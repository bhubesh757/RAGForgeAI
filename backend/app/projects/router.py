"""Project HTTP routes."""

import uuid

from fastapi import APIRouter, Response, status
from fastapi.responses import JSONResponse

from app.api.deps import AppSettings, DbSession
from app.auth.dependencies import CurrentUser
from app.projects import sample, service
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


@router.post(
    "/sample",
    response_model=ProjectOut,
    status_code=status.HTTP_201_CREATED,
    responses={200: {"model": ProjectOut, "description": "The existing sample project"}},
)
async def create_sample_project(
    session: DbSession, user: CurrentUser, settings: AppSettings
) -> ProjectOut | JSONResponse:
    """One-click sample project (201), or the organization's existing one (200)."""
    project, created = await sample.create_sample_project(session, user, settings)
    out = ProjectOut.model_validate(project)
    await session.commit()
    if created:
        return out
    return JSONResponse(status_code=status.HTTP_200_OK, content=out.model_dump(mode="json"))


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
