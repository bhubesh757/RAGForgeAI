"""Saved code pipelines and their execution against a knowledge base."""

import asyncio
import json
import time
import uuid
from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.errors import AppError, ConflictError, NotFoundError, ValidationFailedError
from app.db.models import CodePipeline, KnowledgeBase, User
from app.knowledge_bases.service import get_knowledge_base
from app.observability.logging import get_logger
from app.pipelines import store
from app.pipelines.graph import PipelineDeps, PipelineState, run_pipeline
from app.pipelines.schemas import (
    ContextDocument,
    PipelineCreate,
    PipelineRunRequest,
    PipelineRunResult,
    PipelineUpdate,
)
from app.pipelines.spec import PipelineSpec
from app.pipelines.techniques import Candidate
from app.projects.access import get_accessible_project
from app.providers.llm.base import LLMProvider
from app.providers.llm.gemini import GEMINI_PROVIDER_ID
from app.rag.retriever import embed_query
from app.secrets.auto_llm import auto_llm_provider
from app.secrets.credentials import kb_embedding_provider_detached

EXCERPT_CHARS = 400
_logger = get_logger(__name__)


# ----------------------------------------------------------------------------------- CRUD
async def list_pipelines(
    session: AsyncSession, user: User, project_id: uuid.UUID
) -> list[CodePipeline]:
    """Saved pipelines, newest first."""
    project = await get_accessible_project(session, project_id, user)
    rows = await session.scalars(
        select(CodePipeline)
        .where(CodePipeline.project_id == project.id)
        .order_by(CodePipeline.updated_at.desc())
    )
    return list(rows)


async def get_pipeline(
    session: AsyncSession, user: User, project_id: uuid.UUID, pipeline_id: uuid.UUID
) -> CodePipeline:
    """One saved pipeline or 404."""
    project = await get_accessible_project(session, project_id, user)
    return await get_project_pipeline(session, project.id, pipeline_id)


async def get_project_pipeline(
    session: AsyncSession, project_id: uuid.UUID, pipeline_id: uuid.UUID
) -> CodePipeline:
    """A pipeline of ``project_id`` (access already checked) or 404."""
    pipeline = await session.scalar(
        select(CodePipeline).where(
            CodePipeline.id == pipeline_id, CodePipeline.project_id == project_id
        )
    )
    if pipeline is None:
        raise NotFoundError("Pipeline not found")
    return pipeline


async def _flush(session: AsyncSession, name: str) -> None:
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        raise ConflictError(f"A pipeline named '{name}' already exists in this project") from None


async def create_pipeline(
    session: AsyncSession, user: User, project_id: uuid.UUID, body: PipelineCreate
) -> CodePipeline:
    """Save a new pipeline (its KB, when given, must belong to the project)."""
    project = await get_accessible_project(session, project_id, user)
    if body.knowledge_base_id is not None:
        await get_knowledge_base(session, project.id, body.knowledge_base_id)
    pipeline = CodePipeline(
        project_id=project.id,
        name=body.name.strip(),
        description=body.description,
        spec=body.spec.model_dump(mode="json"),
        knowledge_base_id=body.knowledge_base_id,
        created_by=user.id,
    )
    session.add(pipeline)
    await _flush(session, body.name)
    await session.refresh(pipeline)
    return pipeline


async def update_pipeline(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    pipeline_id: uuid.UUID,
    body: PipelineUpdate,
) -> CodePipeline:
    """Apply a partial update."""
    pipeline = await get_pipeline(session, user, project_id, pipeline_id)
    fields = body.model_fields_set
    if body.name is not None:
        pipeline.name = body.name.strip()
    if body.description is not None:
        pipeline.description = body.description
    if body.spec is not None:
        pipeline.spec = body.spec.model_dump(mode="json")
    if "knowledge_base_id" in fields:
        if body.knowledge_base_id is not None:
            await get_knowledge_base(session, pipeline.project_id, body.knowledge_base_id)
        pipeline.knowledge_base_id = body.knowledge_base_id
    await _flush(session, pipeline.name)
    await session.refresh(pipeline)
    return pipeline


async def delete_pipeline(
    session: AsyncSession, user: User, project_id: uuid.UUID, pipeline_id: uuid.UUID
) -> None:
    """Delete a pipeline."""
    pipeline = await get_pipeline(session, user, project_id, pipeline_id)
    await session.delete(pipeline)
    await session.flush()


# ------------------------------------------------------------------------------ execution
async def build_deps(
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    knowledge_base: KnowledgeBase,
    spec: PipelineSpec,
    emit: Any = None,
) -> tuple[PipelineDeps, LLMProvider]:
    """Bind embedding, both searches and the LLM to one knowledge base of one project."""
    embedder = await kb_embedding_provider_detached(session_factory, knowledge_base, settings)
    llm = await auto_llm_provider(
        session_factory, settings, knowledge_base.project_id, spec.provider, spec.credential
    )
    model = spec.model or (
        settings.gemini_fast_model
        if llm.provider_id == GEMINI_PROVIDER_ID and settings.gemini_fast_model in llm.models
        else llm.default_model
    )
    project_id, kb_id = knowledge_base.project_id, knowledge_base.id

    async def embed(text: str) -> list[float]:
        return await embed_query(text, embedder)

    async def vector_search(embedding: list[float], k: int, source: str) -> list[Candidate]:
        async with session_factory() as session:
            return await store.vector_search(
                session,
                project_id=project_id,
                knowledge_base_id=kb_id,
                embedding=embedding,
                limit=min(k, settings.max_top_k * 2),
                score_threshold=spec.score_threshold,
                source=source,
            )

    async def keyword_search(query: str, k: int, source: str) -> list[Candidate]:
        async with session_factory() as session:
            return await store.keyword_search(
                session,
                project_id=project_id,
                knowledge_base_id=kb_id,
                query=query,
                limit=min(k, settings.max_top_k * 2),
                source=source,
            )

    deps = PipelineDeps(
        embed=embed,
        vector_search=vector_search,
        keyword_search=keyword_search,
        llm=llm,
        model=model,
        emit=emit,
    )
    return deps, llm


async def resolve_run(
    session: AsyncSession, user: User, project_id: uuid.UUID, body: PipelineRunRequest
) -> tuple[PipelineSpec, KnowledgeBase]:
    """Effective spec and knowledge base for a run request (access-checked)."""
    project = await get_accessible_project(session, project_id, user)
    spec = body.spec
    kb_id = body.knowledge_base_id
    if body.pipeline_id is not None:
        saved = await get_project_pipeline(session, project.id, body.pipeline_id)
        spec = spec or PipelineSpec.model_validate(saved.spec)
        kb_id = kb_id or saved.knowledge_base_id
    if kb_id is None:
        raise ValidationFailedError("Choose a knowledge base to run the pipeline against")
    knowledge_base = await get_knowledge_base(session, project.id, kb_id)
    return spec or PipelineSpec(), knowledge_base


def to_result(
    state: PipelineState,
    llm: LLMProvider,
    trace: list[dict[str, Any]],
    started: float,
) -> PipelineRunResult:
    """Package the final graph state."""
    documents = state.get("documents") or []
    return PipelineRunResult(
        answer=state.get("answer", ""),
        citations=state.get("citations") or [],
        documents=[
            ContextDocument(
                chunk_id=c.chunk_id,
                document_id=c.document_id,
                document_name=c.document_name,
                chunk_index=c.chunk_index,
                score=c.score,
                found_by=list(c.sources),
                excerpt=c.content[:EXCERPT_CHARS],
            )
            for c in documents
        ],
        queries=state.get("queries") or [],
        rewrites=state.get("rewrites", 0),
        groundedness=state.get("groundedness"),
        grounded=state.get("grounded"),
        provider=llm.provider_id,
        model=state.get("model", ""),
        finish_reason=state.get("finish_reason"),
        duration_ms=round((time.perf_counter() - started) * 1000, 1),
        trace=trace,
    )


async def execute(
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    spec: PipelineSpec,
    knowledge_base: KnowledgeBase,
    question: str,
    on_event: Any = None,
) -> PipelineRunResult:
    """Run the pipeline; every node event is recorded (and forwarded to ``on_event``)."""
    trace: list[dict[str, Any]] = []

    async def emit(event: dict[str, Any]) -> None:
        trace.append(event)
        if on_event is not None:
            await on_event(event)

    started = time.perf_counter()
    deps, llm = await build_deps(session_factory, settings, knowledge_base, spec, emit)
    async with asyncio.timeout(settings.pipeline_run_timeout_seconds):
        state = await run_pipeline(spec, deps, question)
    return to_result(state, llm, trace, started)


async def stream(
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    spec: PipelineSpec,
    knowledge_base: KnowledgeBase,
    question: str,
) -> AsyncIterator[dict[str, str]]:
    """SSE events: ``node_started`` / ``node_finished`` / ``node_failed``, then ``result``."""
    queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()

    async def forward(event: dict[str, Any]) -> None:
        await queue.put(event)

    async def run() -> PipelineRunResult:
        try:
            return await execute(session_factory, settings, spec, knowledge_base, question, forward)
        finally:
            await queue.put(None)

    task = asyncio.create_task(run())
    try:
        while (event := await queue.get()) is not None:
            yield {"event": event["type"], "data": json.dumps(event, default=str)}
        try:
            result = await task
        except AppError as exc:
            yield {"event": "error", "data": json.dumps({"code": exc.code, "message": exc.message})}
            return
        except TimeoutError:
            yield {
                "event": "error",
                "data": json.dumps({"code": "timeout", "message": "The pipeline timed out"}),
            }
            return
        except Exception as exc:
            _logger.error("pipeline_stream_failed", exc_info=exc)
            yield {
                "event": "error",
                "data": json.dumps({"code": "pipeline_failed", "message": "The pipeline failed"}),
            }
            return
        yield {"event": "result", "data": result.model_dump_json()}
    finally:
        if not task.done():
            task.cancel()
