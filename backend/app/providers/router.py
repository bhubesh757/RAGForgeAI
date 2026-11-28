"""Provider catalog routes (``/embedding-providers``, ``/llm-providers``). Never returns keys."""

from fastapi import APIRouter
from pydantic import BaseModel

from app.api.deps import AppSettings
from app.auth.dependencies import CurrentUser
from app.providers.embeddings.base import EmbeddingProviderInfo
from app.providers.embeddings.registry import list_embedding_providers
from app.providers.llm.base import LLMProviderInfo
from app.providers.llm.registry import list_llm_providers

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
