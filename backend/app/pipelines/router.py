"""Code pipeline routes: presets, compile (topology + code), CRUD, run and live stream."""

import uuid

from fastapi import APIRouter, Response, status
from sse_starlette import EventSourceResponse

from app.api.deps import AppSettings, DbSession
from app.auth.dependencies import CurrentUser
from app.db.session import get_session_factory
from app.flows.schemas import FlowOut
from app.pipelines import flow_bridge, service
from app.pipelines.codegen import generate_code
from app.pipelines.graph import export_topology
from app.pipelines.schemas import (
    CompileRequest,
    CompileResponse,
    FlowFromPipeline,
    PipelineCreate,
    PipelineList,
    PipelineOut,
    PipelineRunRequest,
    PipelineRunResult,
    PipelineUpdate,
    PresetList,
    Topology,
)
from app.pipelines.spec import PRESETS

router = APIRouter(tags=["pipelines"])
PROJECT_PREFIX = "/projects/{project_id}/pipelines"


@router.get("/pipeline-presets", response_model=PresetList)
async def list_presets(_user: CurrentUser) -> PresetList:
    """Built-in technique presets."""
    return PresetList(items=list(PRESETS))


@router.post("/pipelines/compile", response_model=CompileResponse)
async def compile_pipeline(body: CompileRequest, _user: CurrentUser) -> CompileResponse:
    """LangGraph topology (for the flow view) and the exported standalone Python script."""
    return CompileResponse(
        topology=Topology.model_validate(export_topology(body.spec)),
        code=generate_code(body.spec, body.title),
    )


@router.get(PROJECT_PREFIX, response_model=PipelineList)
async def list_pipelines(
    project_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> PipelineList:
    """Saved pipelines."""
    rows = await service.list_pipelines(session, user, project_id)
    return PipelineList(items=[PipelineOut.model_validate(row) for row in rows])


@router.post(PROJECT_PREFIX, response_model=PipelineOut, status_code=status.HTTP_201_CREATED)
async def create_pipeline(
    project_id: uuid.UUID, body: PipelineCreate, session: DbSession, user: CurrentUser
) -> PipelineOut:
    """Save a pipeline."""
    pipeline = await service.create_pipeline(session, user, project_id, body)
    await session.commit()
    return PipelineOut.model_validate(pipeline)


@router.get(PROJECT_PREFIX + "/{pipeline_id}", response_model=PipelineOut)
async def get_pipeline(
    project_id: uuid.UUID, pipeline_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> PipelineOut:
    """One pipeline."""
    return PipelineOut.model_validate(
        await service.get_pipeline(session, user, project_id, pipeline_id)
    )


@router.patch(PROJECT_PREFIX + "/{pipeline_id}", response_model=PipelineOut)
async def update_pipeline(
    project_id: uuid.UUID,
    pipeline_id: uuid.UUID,
    body: PipelineUpdate,
    session: DbSession,
    user: CurrentUser,
) -> PipelineOut:
    """Update a pipeline."""
    pipeline = await service.update_pipeline(session, user, project_id, pipeline_id, body)
    await session.commit()
    return PipelineOut.model_validate(pipeline)


@router.delete(PROJECT_PREFIX + "/{pipeline_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_pipeline(
    project_id: uuid.UUID, pipeline_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> Response:
    """Delete a pipeline."""
    await service.delete_pipeline(session, user, project_id, pipeline_id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/projects/{project_id}/pipeline-runs", response_model=PipelineRunResult)
async def run_pipeline(
    project_id: uuid.UUID,
    body: PipelineRunRequest,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> PipelineRunResult:
    """Run a pipeline to completion and return the answer with its stage trace."""
    spec, knowledge_base = await service.resolve_run(session, user, project_id, body)
    await session.commit()  # release the request connection while the LLM works
    return await service.execute(
        get_session_factory(), settings, spec, knowledge_base, body.question
    )


@router.post("/projects/{project_id}/pipeline-runs/stream", response_class=EventSourceResponse)
async def stream_pipeline(
    project_id: uuid.UUID,
    body: PipelineRunRequest,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> EventSourceResponse:
    """Run a pipeline and stream each LangGraph stage as it starts and finishes (SSE)."""
    spec, knowledge_base = await service.resolve_run(session, user, project_id, body)
    await session.commit()
    return EventSourceResponse(
        service.stream(get_session_factory(), settings, spec, knowledge_base, body.question),
        ping=int(settings.sse_keepalive_seconds),
    )


@router.post(
    PROJECT_PREFIX + "/{pipeline_id}/flow",
    response_model=FlowOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_flow_from_pipeline(
    project_id: uuid.UUID,
    pipeline_id: uuid.UUID,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
    body: FlowFromPipeline | None = None,
) -> FlowOut:
    """Create a deployable flow (Input → KB → code pipeline → Output) from a saved pipeline."""
    flow = await flow_bridge.create_flow_from_pipeline(
        session, user, project_id, pipeline_id, body.name if body else None, settings
    )
    await session.commit()
    await session.refresh(flow)
    return FlowOut.model_validate(flow)
