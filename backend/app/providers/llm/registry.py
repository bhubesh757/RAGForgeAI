"""LLM provider registry: lookup by id and listing."""

from collections.abc import Callable

from app.core.config import Settings
from app.core.errors import ProviderNotConfiguredError, ValidationFailedError
from app.providers.llm.anthropic import ANTHROPIC_PROVIDER_ID, AnthropicLLMProvider
from app.providers.llm.base import LLMProvider, LLMProviderInfo
from app.providers.llm.gemini import GEMINI_PROVIDER_ID, GeminiLLMProvider
from app.providers.llm.local_extractive import (
    LOCAL_EXTRACTIVE_PROVIDER_ID,
    LocalExtractiveLLMProvider,
)

_FACTORIES: dict[str, Callable[[Settings], LLMProvider]] = {
    LOCAL_EXTRACTIVE_PROVIDER_ID: lambda _settings: LocalExtractiveLLMProvider(),
    ANTHROPIC_PROVIDER_ID: AnthropicLLMProvider,
    GEMINI_PROVIDER_ID: GeminiLLMProvider,
}


def llm_provider_ids() -> list[str]:
    """All known LLM provider ids (sorted)."""
    return sorted(_FACTORIES)


def list_llm_providers(settings: Settings) -> list[LLMProviderInfo]:
    """Describe every known LLM provider (configured or not)."""
    return [factory(settings).info() for factory in _FACTORIES.values()]


def get_llm_provider(provider_id: str, settings: Settings) -> LLMProvider:
    """Return a configured LLM provider.

    Raises:
        ValidationFailedError: unknown provider id.
        ProviderNotConfiguredError: provider exists but lacks credentials.
    """
    factory = _FACTORIES.get(provider_id)
    if factory is None:
        raise ValidationFailedError(
            f"Unknown LLM provider '{provider_id}'", details={"available": llm_provider_ids()}
        )
    provider = factory(settings)
    if not provider.configured:
        raise ProviderNotConfiguredError(f"LLM provider '{provider_id}' is not configured")
    return provider
