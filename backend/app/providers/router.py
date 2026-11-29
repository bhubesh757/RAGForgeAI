"""Provider catalog routes (``/embedding-providers``, ``/llm-providers``). Never returns keys."""

import uuid
from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel

from app.api.deps import AppSettings, DbSession
from app.auth.dependencies import CurrentUser
from app.projects.access import get_accessible_project
from app.providers.embeddings.base import EmbeddingProviderInfo
from app.providers.embeddings.registry import list_embedding_providers
from app.providers.llm.base import LLMProviderInfo
from app.providers.llm.registry import list_llm_providers
from app.secrets.credentials import credential_source
from app.secrets.crypto import display_preview
from app.secrets.llm_keys import list_keys

router = APIRouter(tags=["providers"])


class EmbeddingProviderList(BaseModel):
    """List wrapper for embedding providers."""

    items: list[EmbeddingProviderInfo]


class LLMProviderList(BaseModel):
    """List wrapper for LLM providers."""

    items: list[LLMProviderInfo]


@router.get("/embedding-providers", response_model=EmbeddingProviderList)
async def get_embedding_providers(
    _user: CurrentUser, settings: AppSettings
) -> EmbeddingProviderList:
    """List embedding providers with their model, dimension and configured flag."""
    return EmbeddingProviderList(items=list_embedding_providers(settings))


@router.get("/llm-providers", response_model=LLMProviderList)
async def get_llm_providers(_user: CurrentUser, settings: AppSettings) -> LLMProviderList:
    """List LLM providers with their models and configured flag."""
    return LLMProviderList(items=list_llm_providers(settings))


CredentialSourceName = Literal["personal_key", "project_secret", "server"]


class PersonalKeyOption(BaseModel):
    """One of the caller's keys for a provider (never the value)."""

    id: uuid.UUID
    label: str
    preview: str
    is_default: bool


class LLMProviderCredentialInfo(LLMProviderInfo):
    """LLM provider info resolved against a project's credentials."""

    credential_source: CredentialSourceName | None
    builtin: bool
    personal_keys: list[PersonalKeyOption]


class EmbeddingProviderCredentialInfo(EmbeddingProviderInfo):
    """Embedding provider info resolved against a project's credentials."""

    credential_source: CredentialSourceName | None
    builtin: bool
    personal_keys: list[PersonalKeyOption]


class ProjectProviders(BaseModel):
    """Providers as seen by one project and the calling user."""

    llm: list[LLMProviderCredentialInfo]
    embedding: list[EmbeddingProviderCredentialInfo]


@router.get("/projects/{project_id}/providers", response_model=ProjectProviders)
async def get_project_providers(
    project_id: uuid.UUID, session: DbSession, user: CurrentUser, settings: AppSettings
) -> ProjectProviders:
    """Provider catalog where ``configured`` reflects personal keys and project secrets."""
    project = await get_accessible_project(session, project_id, user)
    mine: dict[str, list[PersonalKeyOption]] = {}
    for key in await list_keys(session, user):
        mine.setdefault(key.provider, []).append(
            PersonalKeyOption(
                id=key.id,
                label=key.label,
                preview=display_preview(key.preview),
                is_default=key.is_default,
            )
        )

    async def extra(provider_id: str, configured: bool) -> dict[str, Any]:
        source = await credential_source(session, settings, project.id, provider_id)
        return {
            "configured": configured or source in ("project_secret", "personal_key"),
            "credential_source": source,
            "builtin": configured,
            "personal_keys": mine.get(provider_id, []),
        }

    llm = [
        LLMProviderCredentialInfo(**(i.model_dump() | await extra(i.id, i.configured)))
        for i in list_llm_providers(settings)
    ]
    embedding = [
        EmbeddingProviderCredentialInfo(**(i.model_dump() | await extra(i.id, i.configured)))
        for i in list_embedding_providers(settings)
    ]
    return ProjectProviders(llm=llm, embedding=embedding)
