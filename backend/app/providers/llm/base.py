"""LLM provider interface: request/response models and the provider base class."""

from abc import ABC, abstractmethod

from pydantic import BaseModel

from app.nodes.values import CitationSource, PromptMessage


class LLMProviderInfo(BaseModel):
    """Public description of an LLM provider (never contains credentials)."""

    id: str
    display_name: str
    models: list[str]
    default_model: str
    configured: bool
    local_demo: bool
    supports_temperature: bool


class LLMRequest(BaseModel):
    """A generation request. ``system`` is kept separate from (untrusted) message content.

    No current provider accepts a sampling temperature (see ``supports_temperature``), so
    the request carries none; a provider that supports it should add the field here.
    """

    model: str
    system: str
    messages: list[PromptMessage]
    sources: list[CitationSource] = []
    max_tokens: int


class LLMUsage(BaseModel):
    """Token usage reported by the provider."""

    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class LLMResponse(BaseModel):
    """Generated text plus metadata. ``usage`` is ``None`` when the provider has none."""

    text: str
    model: str
    finish_reason: str | None = None
    usage: LLMUsage | None = None


class LLMProvider(ABC):
    """Generates an answer from a prompt.

    Implementations raise :class:`app.core.errors.ProviderError` /
    :class:`app.core.errors.ProviderRateLimitedError` with client-safe messages.
    """

    provider_id: str
    display_name: str
    local_demo: bool
    supports_temperature: bool

    @property
    @abstractmethod
    def models(self) -> list[str]:
        """Models offered by this provider."""

    @property
    @abstractmethod
    def default_model(self) -> str:
        """Model used when the caller does not choose one."""

    @property
    @abstractmethod
    def configured(self) -> bool:
        """Whether credentials/configuration are present."""

    @abstractmethod
    async def generate(self, request: LLMRequest) -> LLMResponse:
        """Generate a response for ``request``."""

    def info(self) -> LLMProviderInfo:
        """Describe this provider for API listings."""
        return LLMProviderInfo(
            id=self.provider_id,
            display_name=self.display_name,
            models=self.models,
            default_model=self.default_model,
            configured=self.configured,
            local_demo=self.local_demo,
            supports_temperature=self.supports_temperature,
        )
