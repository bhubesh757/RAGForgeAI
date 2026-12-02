"""``rag.retriever``: similarity search over the connected knowledge base."""

from typing import Any, ClassVar

from pydantic import Field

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
)
from app.nodes.rag.log_levels import LOG_INFO, LOG_WARNING
from app.nodes.rag.prompt_template import chat_context
from app.nodes.values import KnowledgeBaseRef
from app.rag.retriever import RetrievalParams, embed_query, resolve_top_k, retrieve
from app.rag.vector_store.base import MetadataFilter
from app.rag.vector_store.pgvector_store import PgVectorStore
from app.secrets.credentials import kb_embedding_provider_detached

RETRIEVER_NODE_TYPE = "rag.retriever"
QUERY_INPUT = "query"
KNOWLEDGE_BASE_INPUT = "knowledge_base"
RETRIEVAL_OUTPUT = "retrieval"
RETRIEVAL_QUERY_KEY = "retrieval_query"
CHAT_MESSAGE_KEY = "message"
MIN_SCORE = -1.0
MAX_SCORE = 1.0


class RetrieverConfig(NodeConfig):
    """Retrieval parameters; ``null`` uses the server defaults."""

    top_k: int | None = Field(
        default=None, ge=1, description="Chunks to return (default from settings; capped)"
    )
    score_threshold: float | None = Field(
        default=None,
        ge=MIN_SCORE,
        le=MAX_SCORE,
        description="Minimum cosine similarity (default from settings)",
    )
    metadata_filter: MetadataFilter = Field(
        default_factory=dict, description="Exact-match filter on chunk/document metadata"
    )


class RetrieverNode(NodeHandler):
    """Embeds the query and returns the most similar chunks with scores."""

    definition: ClassVar[NodeDefinition] = NodeDefinition(
        type=RETRIEVER_NODE_TYPE,
        display_name="Retriever",
        category=NodeCategory.RETRIEVAL,
        description="Finds the chunks most similar to the query in a knowledge base.",
        inputs=[
            PortSpec(name=QUERY_INPUT, type=PortType.TEXT, label="Query"),
            PortSpec(
                name=KNOWLEDGE_BASE_INPUT, type=PortType.KNOWLEDGE_BASE, label="Knowledge base"
            ),
        ],
        outputs=[PortSpec(name=RETRIEVAL_OUTPUT, type=PortType.RETRIEVAL, label="Retrieval")],
    )
    config_model: ClassVar[type[NodeConfig]] = RetrieverConfig

    async def execute(
        self, ctx: NodeExecutionContext, config: NodeConfig, inputs: dict[str, Any]
    ) -> NodeResult:
        """Embed the query (no DB session held), then search within the run's project."""
        assert isinstance(config, RetrieverConfig)  # noqa: S101
        query = str(inputs[QUERY_INPUT])
        chat = chat_context(ctx.variables)
        rewritten = chat.get(RETRIEVAL_QUERY_KEY, "").strip()
        if rewritten and query.strip() == chat.get(CHAT_MESSAGE_KEY, "").strip():
            # Deployment chat: search with the conversation-aware query (v0.5).
            query = rewritten
            await ctx.emit_log(LOG_INFO, "Using the conversation-aware search query")
        reference = KnowledgeBaseRef.model_validate(inputs[KNOWLEDGE_BASE_INPUT])
        async with ctx.session_factory() as session:
            knowledge_base = await get_knowledge_base(
                session, ctx.project_id, reference.knowledge_base_id
            )
        provider = await kb_embedding_provider_detached(
            ctx.session_factory, knowledge_base, ctx.settings
        )
        if config.top_k is not None and resolve_top_k(config.top_k, ctx.settings) < config.top_k:
            await ctx.emit_log(
                LOG_WARNING, f"top_k capped at the server maximum of {ctx.settings.max_top_k}"
            )
        query_embedding = await embed_query(query, provider)
        async with ctx.session_factory() as session:
            result = await retrieve(
                query=query,
                query_embedding=query_embedding,
                project_id=ctx.project_id,
                knowledge_base_id=knowledge_base.id,
                params=RetrievalParams(
                    top_k=config.top_k,
                    score_threshold=config.score_threshold,
                    metadata_filter=config.metadata_filter,
                ),
                vector_store=PgVectorStore(session),
                settings=ctx.settings,
            )
        await ctx.emit_log(LOG_INFO, f"Retrieved {len(result.chunks)} chunk(s)")
        return NodeResult(
            outputs={RETRIEVAL_OUTPUT: result.model_dump(mode="json")},
            metrics=NodeMetrics(provider=provider.provider_id, model=provider.model),
        )
