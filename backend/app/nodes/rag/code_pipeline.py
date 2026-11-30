"""``rag.code_pipeline``: runs a saved LangGraph code pipeline against a knowledge base."""

import uuid
from typing import Any, ClassVar

from pydantic import Field

from app.core.errors import NotFoundError, ValidationFailedError
from app.knowledge_bases.service import get_knowledge_base
from app.nodes.contract import (
    NodeCategory,
    NodeConfig,
    NodeDefinition,
    NodeExecutionContext,
    NodeHandler,
    NodeMetrics,
    NodeResult,
    PortSpec,
    PortType,
    ValidationContext,
    ValidationIssue,
    ValidationSeverity,
)
from app.nodes.rag.log_levels import LOG_INFO, LOG_WARNING
from app.nodes.values import AnswerValue, KnowledgeBaseRef, RetrievalResult, RetrievedChunk
from app.pipelines import service
from app.pipelines.spec import PipelineSpec

CODE_PIPELINE_NODE_TYPE = "rag.code_pipeline"
QUERY_INPUT = "query"
KNOWLEDGE_BASE_INPUT = "knowledge_base"
ANSWER_OUTPUT = "answer"
TEXT_OUTPUT = "text"
RETRIEVAL_OUTPUT = "retrieval"
PIPELINE_ID_FIELD = "pipeline_id"
PIPELINE_NOT_FOUND_CODE = "pipeline_not_found"
PIPELINE_NO_KB_CODE = "pipeline_has_no_knowledge_base"


class CodePipelineConfig(NodeConfig):
    """Which saved code pipeline to run."""

    pipeline_id: uuid.UUID = Field(description="Saved code pipeline in this project")


class CodePipelineNode(NodeHandler):
    """Runs the pipeline's LangGraph (retrieval techniques + generation) as one flow node."""

    definition: ClassVar[NodeDefinition] = NodeDefinition(
        type=CODE_PIPELINE_NODE_TYPE,
        display_name="Code pipeline (LangGraph)",
        category=NodeCategory.RETRIEVAL,
        description=(
            "Runs a saved code pipeline: query expansion, hybrid search, fusion, reranking, "
            "grading, compression and answer generation in one node."
        ),
        inputs=[
            PortSpec(name=QUERY_INPUT, type=PortType.TEXT, label="Query"),
            PortSpec(
                name=KNOWLEDGE_BASE_INPUT,
                type=PortType.KNOWLEDGE_BASE,
                label="Knowledge base",
                required=False,
                description="Defaults to the knowledge base saved on the pipeline",
            ),
        ],
        outputs=[
            PortSpec(name=ANSWER_OUTPUT, type=PortType.ANSWER, label="Answer"),
            PortSpec(name=TEXT_OUTPUT, type=PortType.TEXT, label="Text"),
            PortSpec(name=RETRIEVAL_OUTPUT, type=PortType.RETRIEVAL, label="Retrieval"),
        ],
        timeout_seconds=300.0,
    )
    config_model: ClassVar[type[NodeConfig]] = CodePipelineConfig

    async def validate(self, ctx: ValidationContext, config: NodeConfig) -> list[ValidationIssue]:
        """The pipeline must exist; warn when it has no saved KB (one must then be connected)."""
        assert isinstance(config, CodePipelineConfig)  # noqa: S101
        try:
            pipeline = await service.get_project_pipeline(
                ctx.session, ctx.project_id, config.pipeline_id
            )
        except NotFoundError:
            return [
                ValidationIssue(
                    code=PIPELINE_NOT_FOUND_CODE,
                    message="The selected code pipeline does not exist in this project",
                    field=PIPELINE_ID_FIELD,
                )
            ]
        if pipeline.knowledge_base_id is None:
            return [
                ValidationIssue(
                    code=PIPELINE_NO_KB_CODE,
                    message=(
                        "The pipeline has no saved knowledge base; connect a Knowledge Base node"
                    ),
                    severity=ValidationSeverity.WARNING,
                    field=PIPELINE_ID_FIELD,
                )
            ]
        return []

    async def execute(
        self, ctx: NodeExecutionContext, config: NodeConfig, inputs: dict[str, Any]
    ) -> NodeResult:
        """Load the pipeline and KB, run the LangGraph, and map the result onto the ports."""
        assert isinstance(config, CodePipelineConfig)  # noqa: S101
        query = str(inputs[QUERY_INPUT])
        async with ctx.session_factory() as session:
            pipeline = await service.get_project_pipeline(
                session, ctx.project_id, config.pipeline_id
            )
            raw_ref = inputs.get(KNOWLEDGE_BASE_INPUT)
            if raw_ref is not None:
                knowledge_base_id = KnowledgeBaseRef.model_validate(raw_ref).knowledge_base_id
            elif pipeline.knowledge_base_id is not None:
                knowledge_base_id = pipeline.knowledge_base_id
            else:
                raise ValidationFailedError("Connect a knowledge base or save one on the pipeline")
            knowledge_base = await get_knowledge_base(session, ctx.project_id, knowledge_base_id)
            spec = PipelineSpec.model_validate(pipeline.spec)
            pipeline_name = pipeline.name

        async def log_stage(event: dict[str, Any]) -> None:
            if event["type"] == "node_finished":
                await ctx.emit_log(
                    LOG_INFO, f"{event['node']} finished ({event['duration_ms']} ms)"
                )
            elif event["type"] == "node_failed":
                await ctx.emit_log(LOG_WARNING, f"{event['node']} failed: {event['error']}")

        result = await service.execute(
            ctx.session_factory, ctx.settings, spec, knowledge_base, query, log_stage
        )
        stages = [e["node"] for e in result.trace if e["type"] == "node_finished"]
        answer = AnswerValue(
            text=result.answer,
            citations=result.citations,
            provider=result.provider,
            model=result.model,
            finish_reason=result.finish_reason,
            metadata={
                "pipeline": pipeline_name,
                "stages": stages,
                "queries": result.queries,
                "rewrites": result.rewrites,
                "groundedness": result.groundedness,
            },
        )
        retrieval = RetrievalResult(
            query=query,
            top_k=spec.top_k,
            score_threshold=spec.score_threshold,
            chunks=[
                RetrievedChunk(
                    chunk_id=uuid.UUID(doc.chunk_id),
                    document_id=uuid.UUID(doc.document_id),
                    knowledge_base_id=knowledge_base.id,
                    document_name=doc.document_name,
                    chunk_index=doc.chunk_index,
                    content=doc.excerpt,
                    score=doc.score,
                )
                for doc in result.documents
            ],
        )
        return NodeResult(
            outputs={
                ANSWER_OUTPUT: answer.model_dump(mode="json"),
                TEXT_OUTPUT: result.answer,
                RETRIEVAL_OUTPUT: retrieval.model_dump(mode="json"),
            },
            metrics=NodeMetrics(provider=result.provider, model=result.model),
        )
