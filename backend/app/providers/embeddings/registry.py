"""Embedding provider registry: lookup by id, listing, and KB compatibility checks."""

from collections.abc import Callable

from app.core.config import Settings
from app.core.errors import ProviderNotConfiguredError, ValidationFailedError
from app.db.models import KnowledgeBase
from app.providers.embeddings.base import EmbeddingProvider, EmbeddingProviderInfo
from app.providers.embeddings.gemini import (
    GEMINI_EMBEDDING_PROVIDER_ID,
    GeminiEmbeddingProvider,
)
from app.providers.embeddings.local_hash import LOCAL_HASH_PROVIDER_ID, LocalHashEmbeddingProvider
from app.providers.embeddings.openai import OPENAI_PROVIDER_ID, OpenAIEmbeddingProvider

_FACTORIES: dict[str, Callable[[Settings], EmbeddingProvider]] = {
    LOCAL_HASH_PROVIDER_ID: lambda s: LocalHashEmbeddingProvider(s.local_hash_embedding_dimension),
    OPENAI_PROVIDER_ID: OpenAIEmbeddingProvider,
    GEMINI_EMBEDDING_PROVIDER_ID: GeminiEmbeddingProvider,
}


def list_embedding_providers(settings: Settings) -> list[EmbeddingProviderInfo]:
    """Describe every known embedding provider (configured or not)."""
    return [factory(settings).info() for factory in _FACTORIES.values()]


def get_embedding_provider(provider_id: str, settings: Settings) -> EmbeddingProvider:
    """Return a configured provider.

    Raises:
        ValidationFailedError: unknown provider id.
        ProviderNotConfiguredError: provider exists but lacks credentials.
    """
    factory = _FACTORIES.get(provider_id)
    if factory is None:
        raise ValidationFailedError(
            f"Unknown embedding provider '{provider_id}'",
            details={"available": sorted(_FACTORIES)},
        )
    provider = factory(settings)
    if not provider.configured:
        raise ProviderNotConfiguredError(f"Embedding provider '{provider_id}' is not configured")
    return provider


def get_embedding_provider_for_kb(kb: KnowledgeBase, settings: Settings) -> EmbeddingProvider:
    """Return the provider a knowledge base was created with, verifying it still matches.

    A KB fixes provider, model and dimension at creation; if configuration changed since,
    vectors would be incompatible, so this refuses instead of silently mixing spaces.
    """
    provider = get_embedding_provider(kb.embedding_provider, settings)
    if provider.model != kb.embedding_model or provider.dimension != kb.embedding_dimension:
        raise ProviderNotConfiguredError(
            f"Embedding provider '{kb.embedding_provider}' is now configured with model "
            f"'{provider.model}' ({provider.dimension} dimensions), but this knowledge base "
            f"uses '{kb.embedding_model}' ({kb.embedding_dimension} dimensions)"
        )
    return provider
