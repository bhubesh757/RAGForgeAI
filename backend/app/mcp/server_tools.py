"""Tools RAGForge exposes over MCP, scoped to the API key's project."""

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.errors import NotFoundError, ValidationFailedError
from app.db.models import Document, DocumentStatus, KnowledgeBase, RunSource
from app.deployments import service as deployments
from app.deployments.execution import create_sync_run, execute_sync_run
from app.deployments.urls import invoke_url
from app.knowledge_bases.schemas import MAX_QUERY_CHARS
from app.knowledge_bases.service import get_knowledge_base
from app.nodes.values import AnswerValue
from app.playground.constants import ANSWER_NODE_ID, QUESTION_NODE_ID
from app.playground.graph import build_playground_graph
from app.playground.schemas import PlaygroundConfig
from app.rag.retriever import RetrievalParams, embed_query, retrieve
from app.rag.vector_store.pgvector_store import PgVectorStore
from app.secrets.credentials import kb_embedding_provider


@dataclass(frozen=True)
class ToolContext:
    """Per-request context: the authenticated key's project and app dependencies."""

    session: AsyncSession
    session_factory: async_sessionmaker[AsyncSession]
    settings: Settings
    project_id: uuid.UUID  # the API key's project; every tool is scoped to it
    base_url: str


class ToolArgs(BaseModel):
    """Base for tool argument models (unknown arguments are rejected)."""

    model_config = ConfigDict(extra="forbid")


class NoArgs(ToolArgs):
    """No arguments."""


class SearchArgs(ToolArgs):
    """``search_knowledge_base`` arguments."""

    knowledge_base_id: uuid.UUID = Field(description="Knowledge base id (see list_knowledge_bases)")
    query: str = Field(min_length=1, max_length=MAX_QUERY_CHARS, description="Search query")
    top_k: int | None = Field(default=None, ge=1, description="Number of chunks to return")


class AskArgs(ToolArgs):
    """``ask`` arguments."""

    question: str = Field(min_length=1, description="Question to answer from the documents")
    knowledge_base_id: uuid.UUID | None = Field(
        default=None, description="Knowledge base to use; defaults to the newest one"
    )


class InvokeArgs(ToolArgs):
    """``invoke_deployment`` arguments."""

    slug: str = Field(min_length=1, max_length=48, description="Deployment slug")
    inputs: dict[str, Any] = Field(
        default_factory=dict, description="Inputs keyed by input name or input node id"
    )


ToolHandler = Callable[[ToolContext, Any], Awaitable[Any]]


@dataclass(frozen=True)
class ServerTool:
    """One MCP tool: name, description, argument model and handler."""

    name: str
    description: str
    args_model: type[ToolArgs]
    handler: ToolHandler

    def input_schema(self) -> dict[str, Any]:
        """JSON Schema of the arguments (``type: object``)."""
        schema = self.args_model.model_json_schema()
        schema.pop("title", None)
        schema.setdefault("properties", {})
        schema["type"] = "object"
        return schema

    def descriptor(self) -> dict[str, Any]:
        """The ``tools/list`` entry."""
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.input_schema(),
        }

    def parse(self, arguments: dict[str, Any]) -> ToolArgs:
        """Validate arguments (raises ValidationFailedError with a readable message)."""
        try:
            return self.args_model.model_validate(arguments)
        except ValidationError as exc:
            problems = "; ".join(
                f"{'.'.join(str(p) for p in error['loc']) or 'arguments'}: {error['msg']}"
                for error in exc.errors()
            )
            raise ValidationFailedError(f"Invalid arguments: {problems}") from None


async def _list_knowledge_bases(ctx: ToolContext, _: Any) -> Any:
    documents = (
        select(Document.knowledge_base_id, func.count(Document.id).label("n"))
        .where(Document.project_id == ctx.project_id, Document.status == DocumentStatus.INDEXED)
        .group_by(Document.knowledge_base_id)
        .subquery()
    )
    rows = await ctx.session.execute(
        select(KnowledgeBase, func.coalesce(documents.c.n, 0))
        .outerjoin(documents, documents.c.knowledge_base_id == KnowledgeBase.id)
        .where(KnowledgeBase.project_id == ctx.project_id)
        .order_by(KnowledgeBase.created_at.desc(), KnowledgeBase.id)
    )
    return {
        "knowledge_bases": [
            {
                "id": str(kb.id),
                "name": kb.name,
                "description": kb.description,
                "indexed_documents": int(count),
            }
            for kb, count in rows.all()
        ]
    }


async def _search(ctx: ToolContext, args: Any) -> Any:
    assert isinstance(args, SearchArgs)  # noqa: S101
    knowledge_base = await get_knowledge_base(ctx.session, ctx.project_id, args.knowledge_base_id)
    provider = await kb_embedding_provider(ctx.session, knowledge_base, ctx.settings)
    embedding = await embed_query(args.query, provider)
    result = await retrieve(
        query=args.query,
        query_embedding=embedding,
        project_id=ctx.project_id,
        knowledge_base_id=knowledge_base.id,
        params=RetrievalParams(top_k=args.top_k),
        vector_store=PgVectorStore(ctx.session),
        settings=ctx.settings,
    )
    return {
        "query": result.query,
        "results": [
            {
                "document_name": chunk.document_name,
                "document_id": str(chunk.document_id),
                "chunk_index": chunk.chunk_index,
                "score": round(chunk.score, 4),
                "content": chunk.content,
            }
            for chunk in result.chunks
        ],
    }


async def _default_knowledge_base(ctx: ToolContext) -> uuid.UUID:
    kb_id = await ctx.session.scalar(
        select(KnowledgeBase.id)
        .where(KnowledgeBase.project_id == ctx.project_id)
        .order_by(KnowledgeBase.created_at.desc(), KnowledgeBase.id)
        .limit(1)
    )
    if kb_id is None:
        raise NotFoundError("This project has no knowledge bases")
    return kb_id


async def _ask(ctx: ToolContext, args: Any) -> Any:
    assert isinstance(args, AskArgs)  # noqa: S101
    question = args.question.strip()
    if not question:
        raise ValidationFailedError("The question must not be blank")
    if len(question) > ctx.settings.playground_max_question_chars:
        raise ValidationFailedError(
            f"The question exceeds {ctx.settings.playground_max_question_chars} characters"
        )
    if args.knowledge_base_id is not None:
        kb_id = (await get_knowledge_base(ctx.session, ctx.project_id, args.knowledge_base_id)).id
    else:
        kb_id = await _default_knowledge_base(ctx)
    run = await create_sync_run(
        ctx.session,
        project_id=ctx.project_id,
        graph=build_playground_graph(kb_id, PlaygroundConfig()),
        inputs={QUESTION_NODE_ID: question},
        source=RunSource.PLAYGROUND,
        flow_id=None,
        flow_version=None,
        settings=ctx.settings,
    )
    await ctx.session.commit()
    result = await execute_sync_run(
        run.id, ctx.session_factory, ctx.settings, ctx.settings.deployment_invoke_timeout_seconds
    )
    finished = result.run
    if result.timed_out:
        raise ValidationFailedError("Answering the question timed out")
    if finished.error or not finished.outputs:
        message = str((finished.error or {}).get("message", "The run did not produce an answer"))
        raise ValidationFailedError(message)
    answer = AnswerValue.model_validate(finished.outputs.get(ANSWER_NODE_ID))
    return {
        "answer": answer.text,
        "citations": [
            {
                "label": citation.label,
                "document_name": citation.document_name,
                "chunk_index": citation.chunk_index,
                "excerpt": citation.excerpt,
            }
            for citation in answer.citations
        ],
        "knowledge_base_id": str(kb_id),
        "run_id": str(finished.id),
    }


async def _list_deployments(ctx: ToolContext, _: Any) -> Any:
    rows = await deployments.list_project_deployments(ctx.session, ctx.project_id)
    items = []
    for row in rows:
        graph = await deployments.version_graph(ctx.session, row.deployment.flow_version_id)
        items.append(
            {
                "name": row.deployment.name,
                "slug": row.deployment.slug,
                "status": str(row.deployment.status),
                "flow_version": row.version_number,
                "inputs": deployments.input_names(graph),
                "invoke_url": invoke_url(ctx.base_url, ctx.settings, row.deployment.slug),
            }
        )
    return {"deployments": items}


async def _invoke(ctx: ToolContext, args: Any) -> Any:
    assert isinstance(args, InvokeArgs)  # noqa: S101
    response = await deployments.invoke_deployment(
        ctx.session, ctx.session_factory, ctx.project_id, args.slug, args.inputs, ctx.settings
    )
    return response.model_dump(mode="json")


SERVER_TOOLS: dict[str, ServerTool] = {
    tool.name: tool
    for tool in (
        ServerTool(
            "list_knowledge_bases",
            "List the knowledge bases in this RAGForge project.",
            NoArgs,
            _list_knowledge_bases,
        ),
        ServerTool(
            "search_knowledge_base",
            "Semantic search over one knowledge base; returns the most relevant chunks.",
            SearchArgs,
            _search,
        ),
        ServerTool(
            "ask",
            "Answer a question with retrieval-augmented generation over a knowledge base, "
            "returning the answer with numbered citations.",
            AskArgs,
            _ask,
        ),
        ServerTool(
            "list_deployments",
            "List the deployed flows in this project with their inputs.",
            NoArgs,
            _list_deployments,
        ),
        ServerTool(
            "invoke_deployment",
            "Run a deployed flow synchronously and return its outputs.",
            InvokeArgs,
            _invoke,
        ),
    )
}
