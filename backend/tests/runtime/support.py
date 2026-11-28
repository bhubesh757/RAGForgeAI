"""TEST-ONLY helpers for runtime integration tests."""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.db.models import NodeRun, Organization, Project, Run, RunEventRecord, RunSource
from app.flows.schema import FlowGraph
from app.nodes.registry import NodeRegistry
from app.runtime.runs import create_run


def fast_settings(settings: Settings, **overrides: Any) -> Settings:
    """Settings with short poll/backoff intervals for quick tests."""
    values: dict[str, Any] = {
        "run_cancel_poll_interval_seconds": 0.05,
        "node_retry_backoff_seconds": 0.0,
    }
    values.update(overrides)
    return settings.model_copy(update=values)


async def make_project(session_factory: async_sessionmaker[AsyncSession]) -> uuid.UUID:
    """Insert an organization + project directly."""
    async with session_factory() as session:
        org = Organization(name="Org")
        session.add(org)
        await session.flush()
        project = Project(organization_id=org.id, name="P", description="")
        session.add(project)
        await session.commit()
        return project.id


async def queue_run(
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    registry: NodeRegistry,
    project_id: uuid.UUID,
    graph: FlowGraph,
    inputs: dict[str, str],
) -> uuid.UUID:
    """Create a queued run through the real create_run path."""
    async with session_factory() as session:
        run = await create_run(
            session,
            project_id=project_id,
            graph=graph,
            inputs=inputs,
            source=RunSource.FLOW,
            flow_id=None,
            flow_version=None,
            user_id=None,
            settings=settings,
            registry=registry,
        )
        await session.commit()
        return run.id


async def load_run(
    session_factory: async_sessionmaker[AsyncSession], run_id: uuid.UUID
) -> tuple[Run, dict[str, NodeRun], list[RunEventRecord]]:
    """Fetch a run, its node runs keyed by node id, and its ordered events."""
    async with session_factory() as session:
        run = await session.get(Run, run_id)
        assert run is not None
        node_runs = {
            n.node_id: n
            for n in await session.scalars(select(NodeRun).where(NodeRun.run_id == run_id))
        }
        events = list(
            await session.scalars(
                select(RunEventRecord)
                .where(RunEventRecord.run_id == run_id)
                .order_by(RunEventRecord.sequence)
            )
        )
        return run, node_runs, events
