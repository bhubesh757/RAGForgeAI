"""AI builder and Copilot routes (``/projects/{project_id}/ai``, contract A)."""

import contextlib
import uuid

from fastapi import APIRouter

from app.ai import llm
from app.ai.code_generator import generate_pipeline_code
from app.ai.copilot import run_copilot
from app.ai.flow_generator import generate_flow
from app.ai.pipeline_generator import generate_pipeline, save_pipeline
from app.ai.schemas import (
    AiStatus,
    CopilotRequest,
    CopilotResponse,
    GenerateCodeRequest,
    GenerateCodeResponse,
    GenerateFlowRequest,
    GenerateFlowResponse,
    GeneratePipelineRequest,
    GeneratePipelineResponse,
)
from app.api.deps import AppSettings, DbSession
from app.api.schemas import DESCRIPTION_MAX_LENGTH, NAME_MAX_LENGTH
from app.auth.dependencies import CurrentUser
from app.core.errors import ValidationFailedError
from app.flows import service as flows_service
from app.flows.schemas import FlowCreate, FlowOut
from app.flows.validation import has_errors
from app.knowledge_bases.service import get_knowledge_base
from app.pipelines.schemas import PipelineOut
from app.projects.access import get_accessible_project

router = APIRouter(prefix="/projects/{project_id}/ai", tags=["ai"])


@router.get("/status", response_model=AiStatus)
async def ai_status(
    project_id: uuid.UUID, session: DbSession, user: CurrentUser, settings: AppSettings
) -> AiStatus:
    """The provider/model AI features use for this project (no credentials)."""
    project = await get_accessible_project(session, project_id, user)
    ai = await llm.select_model(settings, project.id)
    return AiStatus(provider=ai.provider_id, model=ai.model, local_demo=ai.local_demo)


@router.post("/flows/generate", response_model=GenerateFlowResponse)
async def generate_flow_route(
    project_id: uuid.UUID,
    body: GenerateFlowRequest,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> GenerateFlowResponse:
    """Generate a validated flow graph; with ``create`` the flow (and v1 when valid) is saved."""
    project = await get_accessible_project(session, project_id, user)
    ai = await llm.select_model(settings, project.id)
    draft = await generate_flow(
        session, settings, ai, project.id, body.prompt, body.knowledge_base_ids, body.name
    )
    flow_out: FlowOut | None = None
    if body.create and draft.graph.nodes:
        flow = await flows_service.create_flow(
            session,
            user,
            project.id,
            FlowCreate(
                name=draft.name[:NAME_MAX_LENGTH],
                description=draft.description[:DESCRIPTION_MAX_LENGTH],
                graph=draft.graph,
            ),
            settings,
        )
        if not has_errors(draft.issues):
            with contextlib.suppress(ValidationFailedError):
                await flows_service.create_version(
                    session, user, project.id, flow.id, "Generated with AI", settings
                )
        await session.commit()
        await session.refresh(flow)
        flow_out = FlowOut.model_validate(flow)
    return GenerateFlowResponse(
        name=draft.name,
        description=draft.description,
        graph=draft.graph,
        explanation=draft.explanation,
        issues=draft.issues,
        flow=flow_out,
        provider=ai.provider_id,
        model=ai.model,
        local_demo=ai.local_demo,
    )


@router.post("/pipelines/generate", response_model=GeneratePipelineResponse)
async def generate_pipeline_route(
    project_id: uuid.UUID,
    body: GeneratePipelineRequest,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> GeneratePipelineResponse:
    """Generate a pipeline spec; with ``save`` it is stored (unique name)."""
    project = await get_accessible_project(session, project_id, user)
    if body.knowledge_base_id is not None:
        await get_knowledge_base(session, project.id, body.knowledge_base_id)
    ai = await llm.select_model(settings, project.id)
    draft = await generate_pipeline(ai, body.prompt)
    pipeline_out: PipelineOut | None = None
    if body.save:
        pipeline = await save_pipeline(session, user, project.id, draft, body.knowledge_base_id)
        await session.commit()
        pipeline_out = PipelineOut.model_validate(pipeline)
        draft.name = pipeline.name
    return GeneratePipelineResponse(
        name=draft.name,
        description=draft.description,
        spec=draft.spec,
        explanation=draft.explanation,
        pipeline=pipeline_out,
        provider=ai.provider_id,
        model=ai.model,
        local_demo=ai.local_demo,
    )


@router.post("/code/generate", response_model=GenerateCodeResponse)
async def generate_code_route(
    project_id: uuid.UUID,
    body: GenerateCodeRequest,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> GenerateCodeResponse:
    """Python source for a pipeline adapted to the request (compile-checked, never run)."""
    project = await get_accessible_project(session, project_id, user)
    ai = await llm.select_model(settings, project.id)
    draft = await generate_pipeline_code(ai, body.prompt, body.spec)
    return GenerateCodeResponse(
        code=draft.code,
        explanation=draft.explanation,
        provider=ai.provider_id,
        model=ai.model,
        local_demo=ai.local_demo,
    )


@router.post("/copilot", response_model=CopilotResponse)
async def copilot_route(
    project_id: uuid.UUID,
    body: CopilotRequest,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> CopilotResponse:
    """Reply plus proposals; nothing is created server-side."""
    project = await get_accessible_project(session, project_id, user)
    ai = await llm.select_model(settings, project.id)
    return await run_copilot(session, settings, ai, project.id, body.messages)
