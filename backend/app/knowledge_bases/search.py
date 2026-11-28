"""Knowledge base search endpoint service (embed query → filtered vector search)."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.models import User
from app.knowledge_bases.schemas import SearchRequest
from app.knowledge_bases.service import get_accessible_knowledge_base
from app.nodes.values import RetrievalResult
from app.providers.embeddings.registry import get_embedding_provider_for_kb
from app.rag.retriever import RetrievalParams, embed_query, retrieve
from app.rag.vector_store.pgvector_store import PgVectorStore


async def search_knowledge_base(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    body: SearchRequest,
    settings: Settings,
) -> RetrievalResult:
    """Search one knowledge base of an accessible project."""
    knowledge_base = await get_accessible_knowledge_base(
        session, user, project_id, knowledge_base_id
    )
    provider = get_embedding_provider_for_kb(knowledge_base, settings)
    query_embedding = await embed_query(body.query, provider)
    return await retrieve(
        query=body.query,
        query_embedding=query_embedding,
        project_id=project_id,
        knowledge_base_id=knowledge_base_id,
        params=RetrievalParams(
            top_k=body.top_k,
            score_threshold=body.score_threshold,
            metadata_filter=body.metadata_filter,
        ),
        vector_store=PgVectorStore(session),
        settings=settings,
    )
