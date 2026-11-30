"""Deploy bridge: turn a saved code pipeline into a flow that can be deployed.

Kept apart from :mod:`app.pipelines.service` because the flow service imports the node registry,
which imports the ``rag.code_pipeline`` node, which imports the pipeline service.
"""

import contextlib
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import ValidationFailedError
from app.db.models import CodePipeline, Flow, User
from app.flows import service as flow_service
from app.flows.schema import FlowEdge, FlowGraph, FlowNode, Position
from app.flows.schemas import FlowCreate
from app.pipelines.service import get_pipeline

FLOW_X_STEP = 320.0


def _pipeline_graph(pipeline: CodePipeline, knowledge_base_id: uuid.UUID) -> FlowGraph:
    """``Input(question) → Knowledge base → Code pipeline → Output(answer)``."""
    nodes = [
        FlowNode(id="question", type="core.input", config={"name": "question"}),
        FlowNode(
            id="knowledge_base",
            type="rag.knowledge_base",
            config={"knowledge_base_id": str(knowledge_base_id)},
            position=Position(x=0, y=200),
        ),
        FlowNode(
            id="pipeline",
            type="rag.code_pipeline",
            config={"pipeline_id": str(pipeline.id)},
            position=Position(x=FLOW_X_STEP, y=100),
        ),
        FlowNode(
            id="answer",
            type="core.output",
            config={"name": "answer"},
            position=Position(x=FLOW_X_STEP * 2, y=100),
        ),
    ]

    def edge(source: str, source_port: str, target: str, target_port: str) -> FlowEdge:
        return FlowEdge(
            id=f"{source}-{target}",
            source=source,
            source_port=source_port,
            target=target,
            target_port=target_port,
        )

    return FlowGraph(
        nodes=nodes,
        edges=[
            edge("question", "text", "pipeline", "query"),
            edge("knowledge_base", "knowledge_base", "pipeline", "knowledge_base"),
            edge("pipeline", "answer", "answer", "value"),
        ],
    )


async def create_flow_from_pipeline(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    pipeline_id: uuid.UUID,
    name: str | None,
    settings: Settings,
) -> Flow:
    """A deployable flow wrapping the pipeline (v1 saved when valid)."""
    pipeline = await get_pipeline(session, user, project_id, pipeline_id)
    if pipeline.knowledge_base_id is None:
        raise ValidationFailedError("Save a knowledge base on the pipeline before creating a flow")
    flow = await flow_service.create_flow(
        session,
        user,
        pipeline.project_id,
        FlowCreate(
            name=(name or f"{pipeline.name} (flow)")[:200],
            description=pipeline.description,
            graph=_pipeline_graph(pipeline, pipeline.knowledge_base_id),
        ),
        settings,
    )
    with contextlib.suppress(ValidationFailedError):
        await flow_service.create_version(
            session, user, pipeline.project_id, flow.id, "Created from code pipeline", settings
        )
    return flow
