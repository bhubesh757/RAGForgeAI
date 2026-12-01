"""Project CRUD and overview, always scoped to the caller's organization."""

import uuid
from typing import Any

from sqlalchemy import Select, exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.models import (
    Deployment,
    DeploymentShare,
    Document,
    DocumentStatus,
    EvalRun,
    Flow,
    KnowledgeBase,
    Project,
    Run,
    RunSource,
    User,
)
from app.ingestion.storage import get_storage, project_prefix
from app.observability.logging import get_logger
from app.projects.access import get_accessible_project
from app.projects.schemas import (
    Onboarding,
    ProjectCounts,
    ProjectCreate,
    ProjectOut,
    ProjectOverview,
    ProjectUpdate,
)
from app.runs.schemas import RunSummary

_logger = get_logger(__name__)


async def list_projects(session: AsyncSession, user: User) -> list[Project]:
    """Projects in the caller's organization, newest first."""
    result = await session.scalars(
        select(Project)
        .where(Project.organization_id == user.organization_id)
        .order_by(Project.created_at.desc(), Project.id)
    )
    return list(result)


async def create_project(session: AsyncSession, user: User, data: ProjectCreate) -> Project:
    """Create a project in the caller's organization."""
    project = Project(
        organization_id=user.organization_id, name=data.name, description=data.description
    )
    session.add(project)
    await session.flush()
    await session.refresh(project)
    return project


async def update_project(
    session: AsyncSession, user: User, project_id: uuid.UUID, data: ProjectUpdate
) -> Project:
    """Apply a partial update to an accessible project."""
    project = await get_accessible_project(session, project_id, user)
    if data.name is not None:
        project.name = data.name
    if data.description is not None:
        project.description = data.description
    await session.flush()
    await session.refresh(project)
    return project


async def delete_project(
    session: AsyncSession, user: User, project_id: uuid.UUID, settings: Settings
) -> None:
    """Delete an accessible project and its stored files.

    Database children cascade. Files are removed only after the commit so a failed
    transaction never loses data; a file removal failure leaves orphans (logged).
    """
    project = await get_accessible_project(session, project_id, user)
    await session.delete(project)
    await session.commit()
    try:
        await get_storage(settings).delete_prefix(project_prefix(project_id))
    except OSError:
        _logger.warning("project_files_not_removed", project_id=str(project_id))


async def _count(session: AsyncSession, statement: Select[int]) -> int:
    return int(await session.scalar(statement) or 0)


async def get_overview(
    session: AsyncSession, user: User, project_id: uuid.UUID, settings: Settings
) -> ProjectOverview:
    """Real resource counts plus the most recent runs for a project."""
    project = await get_accessible_project(session, project_id, user)
    counts = ProjectCounts(
        knowledge_bases=await _count(
            session,
            select(func.count())
            .select_from(KnowledgeBase)
            .where(KnowledgeBase.project_id == project.id),
        ),
        documents=await _count(
            session,
            select(func.count())
            .select_from(Document)
            .where(Document.project_id == project.id, Document.status != DocumentStatus.DELETED),
        ),
        flows=await _count(
            session, select(func.count()).select_from(Flow).where(Flow.project_id == project.id)
        ),
        runs=await _count(
            session, select(func.count()).select_from(Run).where(Run.project_id == project.id)
        ),
    )
    recent = await session.scalars(
        select(Run)
        .where(Run.project_id == project.id)
        .order_by(Run.created_at.desc(), Run.id)
        .limit(settings.overview_recent_runs)
    )
    return ProjectOverview(
        project=ProjectOut.model_validate(project),
        counts=counts,
        recent_runs=[RunSummary.model_validate(run) for run in recent],
        onboarding=await get_onboarding(session, project.id),
    )


async def _exists(session: AsyncSession, statement: Select[Any]) -> bool:
    return bool(await session.scalar(select(exists(statement))))


async def get_onboarding(session: AsyncSession, project_id: uuid.UUID) -> Onboarding:
    """Getting-started checklist derived from the project's rows."""

    def run_from(*sources: RunSource) -> Select[Any]:
        return select(Run.id).where(Run.project_id == project_id, Run.source.in_(sources))

    return Onboarding(
        documents_indexed=await _exists(
            session,
            select(Document.id).where(
                Document.project_id == project_id, Document.status == DocumentStatus.INDEXED
            ),
        ),
        playground_asked=await _exists(session, run_from(RunSource.PLAYGROUND)),
        flow_run=await _exists(session, run_from(RunSource.FLOW)),
        evaluation_run=await _exists(
            session, select(EvalRun.id).where(EvalRun.project_id == project_id)
        ),
        deployment_created=await _exists(
            session, select(Deployment.id).where(Deployment.project_id == project_id)
        ),
        share_enabled=await _exists(
            session,
            select(DeploymentShare.id).where(
                DeploymentShare.project_id == project_id, DeploymentShare.enabled.is_(True)
            ),
        ),
    )
