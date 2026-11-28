"""Embedding provider interface shared by every implementation."""

from abc import ABC, abstractmethod

from pydantic import BaseModel


class EmbeddingProviderInfo(BaseModel):
    """Public description of an embedding provider (never contains credentials)."""

    id: str
    display_name: str
    model: str
    dimension: int
    configured: bool
    local_demo: bool


class EmbeddingProvider(ABC):
    """Turns texts into fixed-dimension vectors.

    Implementations must return exactly one vector of length :attr:`dimension` per input
    text, in input order, and raise :class:`app.core.errors.ProviderError` (or
    :class:`app.core.errors.ProviderRateLimitedError`) on upstream failures.
    """

    provider_id: str
    display_name: str
    local_demo: bool

    @property
    @abstractmethod
    def model(self) -> str:
        """Model identifier the vectors are produced with."""

    @property
    @abstractmethod
    def dimension(self) -> int:
        """Length of every produced vector."""

    @property
    @abstractmethod
    def configured(self) -> bool:
        """Whether the provider has everything it needs (e.g. credentials) to run."""

    @abstractmethod
    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed ``texts`` and return one vector per text, in order."""

    def info(self) -> EmbeddingProviderInfo:
        """Describe this provider for API listings."""
        return EmbeddingProviderInfo(
            id=self.provider_id,
            display_name=self.display_name,
            model=self.model,
            dimension=self.dimension,
            configured=self.configured,
            local_demo=self.local_demo,
        )
