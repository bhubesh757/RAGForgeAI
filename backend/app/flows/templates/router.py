"""Flow template gallery and create-from-template routes."""

import contextlib
import uuid

from fastapi import APIRouter, status

from app.api.deps import AppSettings, DbSession
from app.auth.dependencies import CurrentUser
from app.core.errors import NotFoundError, ValidationFailedError
from app.flows import service
from app.flows.schemas import FlowCreate, FlowOut
from app.flows.templates.definitions import FLOW_TEMPLATES, get_flow_template
from app.flows.templates.schemas import FlowFromTemplate, FlowTemplateOut
from app.knowledge_bases.service import get_knowledge_base
from app.projects.access import get_accessible_project

router = APIRouter(tags=["flow-templates"])


@router.get("/flow-templates", response_model=list[FlowTemplateOut])
async def list_flow_templates(_user: CurrentUser) -> list[FlowTemplateOut]:
    """Every built-in flow template."""
    return [
        FlowTemplateOut(
            id=template.id,
            name=template.name,
            description=template.description,
            tags=list(template.tags),
            node_count=template.node_count,
        )
        for template in FLOW_TEMPLATES
    ]


@router.post(
    "/projects/{project_id}/flows/from-template",
    response_model=FlowOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_flow_from_template(
    project_id: uuid.UUID,
    body: FlowFromTemplate,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> FlowOut:
    """Create a flow from a template (KB must belong to the project); saves v1 when valid."""
    project = await get_accessible_project(session, project_id, user)
    template = get_flow_template(body.template_id)
    if template is None:
        raise NotFoundError(f"Flow template '{body.template_id}' not found")
    if body.knowledge_base_id is not None:
        await get_knowledge_base(session, project.id, body.knowledge_base_id)
    flow = await service.create_flow(
        session,
        user,
        project.id,
        FlowCreate(
            name=body.name or template.name,
            description=template.description,
            graph=template.build(body.knowledge_base_id),
        ),
        settings,
    )
    # Save version 1 when the template is valid as created (e.g. a KB was chosen), so the flow
    # can be deployed right away; otherwise it stays a draft for the user to finish.
    with contextlib.suppress(ValidationFailedError):
        await service.create_version(
            session, user, project.id, flow.id, "Created from template", settings
        )
    await session.commit()
    await session.refresh(flow)
    return FlowOut.model_validate(flow)
