"""Google Gemini embedding provider (``batchEmbedContents`` REST API)."""

from typing import Any

import httpx

from app.core.config import Settings
from app.core.errors import ProviderError
from app.providers.embeddings.base import EmbeddingProvider
from app.providers.gemini_http import DEFAULT_RETRY_BASE_DELAY_SECONDS, GeminiClient

GEMINI_EMBEDDING_PROVIDER_ID = "gemini"
_DISPLAY_NAME = "Google Gemini embeddings"
_BATCH_METHOD = "batchEmbedContents"
_MAX_BATCH_SIZE = 100  # Gemini's per-request limit for batchEmbedContents.


class GeminiEmbeddingProvider(EmbeddingProvider):
    """Embeds texts with Gemini at a fixed output dimension (``gemini_embedding_dimension``)."""

    provider_id = GEMINI_EMBEDDING_PROVIDER_ID
    display_name = _DISPLAY_NAME
    local_demo = False

    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        retry_base_delay_seconds: float = DEFAULT_RETRY_BASE_DELAY_SECONDS,
    ) -> None:
        """Create the provider; ``transport``/``retry_base_delay_seconds`` are for tests."""
        self._client = GeminiClient(
            settings,
            purpose="Embedding",
            transport=transport,
            retry_base_delay_seconds=retry_base_delay_seconds,
        )
        self._model = settings.gemini_embedding_model
        self._dimension = settings.gemini_embedding_dimension

    @property
    def model(self) -> str:
        """Configured embedding model."""
        return self._model

    @property
    def dimension(self) -> int:
        """Requested output dimension (validated against every response)."""
        return self._dimension

    @property
    def configured(self) -> bool:
        """True when an API key is set."""
        return self._client.configured

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed ``texts`` in batches of at most 100, preserving order."""
        vectors: list[list[float]] = []
        for start in range(0, len(texts), _MAX_BATCH_SIZE):
            batch = texts[start : start + _MAX_BATCH_SIZE]
            payload = await self._client.post(self._model, _BATCH_METHOD, self._body(batch))
            vectors.extend(self._parse(payload, expected=len(batch)))
        return vectors

    def _body(self, texts: list[str]) -> dict[str, Any]:
        """Build one ``batchEmbedContents`` request."""
        return {
            "requests": [
                {
                    "model": f"models/{self._model}",
                    "content": {"parts": [{"text": text}]},
                    "outputDimensionality": self._dimension,
                }
                for text in texts
            ]
        }

    def _parse(self, payload: dict[str, Any], *, expected: int) -> list[list[float]]:
        """Validate count and dimension of returned vectors."""
        try:
            vectors = [[float(v) for v in item["values"]] for item in payload["embeddings"]]
        except (KeyError, TypeError, ValueError):
            raise ProviderError("Gemini embeddings returned a malformed response") from None
        if len(vectors) != expected:
            raise ProviderError("Gemini embeddings returned an unexpected number of vectors")
        if any(len(vector) != self._dimension for vector in vectors):
            raise ProviderError(
                "Gemini embeddings returned vectors of an unexpected dimension "
                f"(expected {self._dimension})"
            )
        return vectors
