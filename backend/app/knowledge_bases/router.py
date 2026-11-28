"""HTTP routes for knowledge bases, documents, chunks and search (no domain logic here)."""

import uuid

from fastapi import APIRouter, Request, Response, status

from app.api.deps import AppSettings, DbSession
from app.auth.dependencies import CurrentUser
from app.knowledge_bases import documents, service
from app.knowledge_bases.schemas import (
    ChunkList,
    ChunkOut,
    DocumentList,
    DocumentOut,
    KnowledgeBaseCreate,
    KnowledgeBaseList,
    KnowledgeBaseOut,
    KnowledgeBaseUpdate,
    SearchRequest,
)
from app.knowledge_bases.search import search_knowledge_base
from app.knowledge_bases.upload_form import extract_upload
from app.nodes.values import RetrievalResult

router = APIRouter(prefix="/projects/{project_id}/knowledge-bases", tags=["knowledge-bases"])

_DOCUMENT_PATH = "/{knowledge_base_id}/documents/{document_id}"


@router.get("", response_model=KnowledgeBaseList)
async def list_knowledge_bases(
    project_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> KnowledgeBaseList:
    """List knowledge bases with document/chunk counts."""
    return KnowledgeBaseList(items=await service.list_knowledge_bases(session, user, project_id))


@router.post("", response_model=KnowledgeBaseOut, status_code=status.HTTP_201_CREATED)
async def create_knowledge_base(
    project_id: uuid.UUID,
    body: KnowledgeBaseCreate,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> KnowledgeBaseOut:
    """Create a knowledge base."""
    knowledge_base = await service.create_knowledge_base(session, user, project_id, body, settings)
    response = await service.to_response(session, knowledge_base)
    await session.commit()
    return response


@router.get("/{knowledge_base_id}", response_model=KnowledgeBaseOut)
async def get_knowledge_base(
    project_id: uuid.UUID, knowledge_base_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> KnowledgeBaseOut:
    """Get one knowledge base."""
    knowledge_base = await service.get_accessible_knowledge_base(
        session, user, project_id, knowledge_base_id
    )
    return await service.to_response(session, knowledge_base)


@router.patch("/{knowledge_base_id}", response_model=KnowledgeBaseOut)
async def update_knowledge_base(
    project_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    body: KnowledgeBaseUpdate,
    session: DbSession,
    user: CurrentUser,
) -> KnowledgeBaseOut:
    """Rename or re-describe a knowledge base."""
    knowledge_base = await service.update_knowledge_base(
        session, user, project_id, knowledge_base_id, body
    )
    response = await service.to_response(session, knowledge_base)
    await session.commit()
    return response


@router.delete("/{knowledge_base_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_knowledge_base(
    project_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> Response:
    """Delete a knowledge base, its documents, chunks and files."""
    await service.delete_knowledge_base(session, user, project_id, knowledge_base_id, settings)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{knowledge_base_id}/documents",
    response_model=DocumentOut,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_document(
    project_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    request: Request,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> DocumentOut:
    """Upload a document (multipart field ``file``); ingestion runs in the worker."""
    await service.get_accessible_knowledge_base(session, user, project_id, knowledge_base_id)
    upload = await extract_upload(request, settings)
    document = await documents.upload_document(
        session,
        user,
        project_id,
        knowledge_base_id,
        filename=upload.filename,
        data=upload.data,
        settings=settings,
    )
    await session.commit()
    return DocumentOut.model_validate(document)


@router.get("/{knowledge_base_id}/documents", response_model=DocumentList)
async def list_documents(
    project_id: uuid.UUID, knowledge_base_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> DocumentList:
    """List documents of a knowledge base."""
    items = await documents.list_documents(session, user, project_id, knowledge_base_id)
    return DocumentList(items=[DocumentOut.model_validate(item) for item in items])


@router.get(_DOCUMENT_PATH, response_model=DocumentOut)
async def get_document(
    project_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    document_id: uuid.UUID,
    session: DbSession,
    user: CurrentUser,
) -> DocumentOut:
    """Get one document."""
    document = await documents.get_document(
        session, user, project_id, knowledge_base_id, document_id
    )
    return DocumentOut.model_validate(document)


@router.delete(_DOCUMENT_PATH, status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    project_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    document_id: uuid.UUID,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> Response:
    """Delete a document, its chunks/vectors and its stored file."""
    await documents.delete_document(
        session, user, project_id, knowledge_base_id, document_id, settings
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    _DOCUMENT_PATH + "/reindex", response_model=DocumentOut, status_code=status.HTTP_202_ACCEPTED
)
async def reindex_document(
    project_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    document_id: uuid.UUID,
    session: DbSession,
    user: CurrentUser,
) -> DocumentOut:
    """Re-queue ingestion (allowed for indexed and failed documents)."""
    document = await documents.reindex_document(
        session, user, project_id, knowledge_base_id, document_id
    )
    await session.commit()
    return DocumentOut.model_validate(document)


@router.get(_DOCUMENT_PATH + "/chunks", response_model=ChunkList)
async def list_chunks(
    project_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    document_id: uuid.UUID,
    session: DbSession,
    user: CurrentUser,
) -> ChunkList:
    """List a document's chunks (without vectors)."""
    chunks = await documents.list_chunks(session, user, project_id, knowledge_base_id, document_id)
    return ChunkList(items=[ChunkOut.model_validate(chunk) for chunk in chunks])


@router.post("/{knowledge_base_id}/search", response_model=RetrievalResult)
async def search(
    project_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    body: SearchRequest,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> RetrievalResult:
    """Similarity search with top_k, score threshold and metadata filters."""
    return await search_knowledge_base(session, user, project_id, knowledge_base_id, body, settings)
