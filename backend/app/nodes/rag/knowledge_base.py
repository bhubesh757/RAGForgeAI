"""``rag.knowledge_base``: selects a knowledge base of the current project."""

import uuid
from typing import Any, ClassVar

from pydantic import Field

from app.core.errors import NotFoundError
from app.knowledge_bases.service import get_knowledge_base
from app.nodes.contract import (
    NodeCategory,
    NodeConfig,
    NodeDefinition,
    NodeExecutionContext,
    NodeHandler,
    NodeResult,
    PortSpec,
    PortType,
    ValidationContext,
    ValidationIssue,
)
from app.nodes.values import KnowledgeBaseRef

KNOWLEDGE_BASE_NODE_TYPE = "rag.knowledge_base"
KNOWLEDGE_BASE_OUTPUT = "knowledge_base"
KNOWLEDGE_BASE_NOT_FOUND_CODE = "knowledge_base_not_found"
KNOWLEDGE_BASE_ID_FIELD = "knowledge_base_id"


class KnowledgeBaseConfig(NodeConfig):
    """Which knowledge base to use."""

    knowledge_base_id: uuid.UUID = Field(description="Knowledge base in this project")


class KnowledgeBaseNode(NodeHandler):
    """Emits a reference to a knowledge base after checking it exists in the project."""

    definition: ClassVar[NodeDefinition] = NodeDefinition(
        type=KNOWLEDGE_BASE_NODE_TYPE,
        display_name="Knowledge Base",
        category=NodeCategory.KNOWLEDGE,
        description="Selects a knowledge base of this project for retrieval.",
        outputs=[
            PortSpec(
                name=KNOWLEDGE_BASE_OUTPUT, type=PortType.KNOWLEDGE_BASE, label="Knowledge base"
            )
        ],
    )
    config_model: ClassVar[type[NodeConfig]] = KnowledgeBaseConfig

    async def validate(self, ctx: ValidationContext, config: NodeConfig) -> list[ValidationIssue]:
        """Report a missing / foreign knowledge base."""
        assert isinstance(config, KnowledgeBaseConfig)  # noqa: S101
        try:
            await get_knowledge_base(ctx.session, ctx.project_id, config.knowledge_base_id)
        except NotFoundError:
            return [
                ValidationIssue(
                    code=KNOWLEDGE_BASE_NOT_FOUND_CODE,
                    message="The selected knowledge base does not exist in this project",
                    field=KNOWLEDGE_BASE_ID_FIELD,
                )
            ]
        return []

    async def execute(
        self, ctx: NodeExecutionContext, config: NodeConfig, inputs: dict[str, Any]
    ) -> NodeResult:
        """Load the KB (scoped to the run's project) and emit its reference."""
        assert isinstance(config, KnowledgeBaseConfig)  # noqa: S101
        async with ctx.session_factory() as session:
            knowledge_base = await get_knowledge_base(
                session, ctx.project_id, config.knowledge_base_id
            )
        reference = KnowledgeBaseRef(knowledge_base_id=knowledge_base.id, name=knowledge_base.name)
        return NodeResult(outputs={KNOWLEDGE_BASE_OUTPUT: reference.model_dump(mode="json")})
