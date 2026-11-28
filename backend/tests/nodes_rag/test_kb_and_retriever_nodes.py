"""Knowledge base and retriever nodes against PostgreSQL (project scoping, retrieval)."""

import uuid

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.errors import NotFoundError
from app.nodes.contract import ValidationContext
from app.nodes.rag.knowledge_base import KnowledgeBaseConfig, KnowledgeBaseNode
from app.nodes.rag.retriever import RetrieverConfig, RetrieverNode
from app.nodes.values import KnowledgeBaseRef, RetrievalResult
from tests.conftest import DrainJobs
from tests.knowledge_bases.helpers import create_kb, create_project, upload_ok
from tests.nodes_rag.support import LogSink, make_context

pytestmark = pytest.mark.integration

TEXT = (
    "Our office is open Monday to Friday from nine to five.\n\n"
    "Parking is available in the basement garage for visitors.\n\n"
    "The cafeteria serves lunch between noon and two."
)


async def _indexed_kb(
    client: httpx.AsyncClient, headers: dict[str, str], drain_jobs: DrainJobs
) -> tuple[uuid.UUID, uuid.UUID]:
    project_id = await create_project(client, headers)
    kb = await create_kb(client, headers, project_id, chunk_size=100, chunk_overlap=0)
    await upload_ok(client, headers, project_id, kb["id"], "office.txt", TEXT.encode())
    await drain_jobs()
    return uuid.UUID(project_id), uuid.UUID(kb["id"])


async def test_knowledge_base_node_validates_and_emits_reference(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
) -> None:
    project_id = uuid.UUID(await create_project(client, auth_headers))
    kb = await create_kb(client, auth_headers, str(project_id), name="Office")
    other_project = uuid.UUID(await create_project(client, auth_headers, name="other"))
    node = KnowledgeBaseNode()
    config = KnowledgeBaseConfig(knowledge_base_id=uuid.UUID(kb["id"]))

    async with session_factory() as session:
        own = ValidationContext(project_id=project_id, session=session, settings=settings)
        assert await node.validate(own, config) == []
        foreign = ValidationContext(project_id=other_project, session=session, settings=settings)
        [issue] = await node.validate(foreign, config)
        assert issue.code == "knowledge_base_not_found"

    result = await node.execute(
        make_context(settings, project_id=project_id, session_factory=session_factory), config, {}
    )
    reference = KnowledgeBaseRef.model_validate(result.outputs["knowledge_base"])
    assert (str(reference.knowledge_base_id), reference.name) == (kb["id"], "Office")

    with pytest.raises(NotFoundError):
        await node.execute(
            make_context(settings, project_id=other_project, session_factory=session_factory),
            config,
            {},
        )


async def test_retriever_node_returns_relevant_chunks(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    drain_jobs: DrainJobs,
) -> None:
    project_id, kb_id = await _indexed_kb(client, auth_headers, drain_jobs)
    logs = LogSink()
    ctx = make_context(settings, project_id=project_id, session_factory=session_factory, logs=logs)
    result = await RetrieverNode().execute(
        ctx,
        RetrieverConfig(top_k=settings.max_top_k + 5),
        {
            "query": "Where can visitors park?",
            "knowledge_base": {"knowledge_base_id": str(kb_id), "name": "kb"},
        },
    )
    retrieval = RetrievalResult.model_validate(result.outputs["retrieval"])
    assert retrieval.top_k == settings.max_top_k
    assert "Parking" in retrieval.chunks[0].content
    assert result.metrics.provider == "local-hash"
    assert any(level == "warning" for level, _ in logs.lines)


async def test_retriever_node_refuses_foreign_knowledge_base(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    drain_jobs: DrainJobs,
) -> None:
    _, kb_id = await _indexed_kb(client, auth_headers, drain_jobs)
    other_project = uuid.UUID(await create_project(client, auth_headers, name="other"))
    ctx = make_context(settings, project_id=other_project, session_factory=session_factory)
    with pytest.raises(NotFoundError):
        await RetrieverNode().execute(
            ctx,
            RetrieverConfig(),
            {"query": "park", "knowledge_base": {"knowledge_base_id": str(kb_id), "name": "kb"}},
        )
