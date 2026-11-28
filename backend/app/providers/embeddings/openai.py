"""OpenAI-compatible ``/embeddings`` provider over httpx (timeouts, retries, error mapping)."""

import asyncio
from typing import Any

import httpx

from app.core.config import Settings
from app.core.errors import ProviderError, ProviderRateLimitedError
from app.providers.embeddings.base import EmbeddingProvider

OPENAI_PROVIDER_ID = "openai"
_DISPLAY_NAME = "OpenAI-compatible embeddings"
_EMBEDDINGS_PATH = "/embeddings"
_RETRY_BASE_DELAY_SECONDS = 0.5
_HTTP_TOO_MANY_REQUESTS = 429
_HTTP_UNAUTHORIZED = 401
_HTTP_FORBIDDEN = 403
_HTTP_SERVER_ERROR_MIN = 500


class OpenAIEmbeddingProvider(EmbeddingProvider):
    """Calls an OpenAI-compatible embeddings endpoint. Configured only with an API key."""

    provider_id = OPENAI_PROVIDER_ID
    display_name = _DISPLAY_NAME
    local_demo = False

    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        retry_base_delay_seconds: float = _RETRY_BASE_DELAY_SECONDS,
    ) -> None:
        """Create the provider from settings.

        ``transport`` lets tests inject :class:`httpx.MockTransport`; production uses the
        default network transport.
        """
        self._api_key = (
            settings.openai_api_key.get_secret_value() if settings.openai_api_key else ""
        )
        self._base_url = settings.openai_base_url.rstrip("/")
        self._model = settings.openai_embedding_model
        self._dimension = settings.openai_embedding_dimension
        self._timeout = settings.provider_timeout_seconds
        self._max_retries = settings.provider_max_retries
        self._transport = transport
        self._retry_base_delay = retry_base_delay_seconds

    @property
    def model(self) -> str:
        """Configured embedding model."""
        return self._model

    @property
    def dimension(self) -> int:
        """Configured embedding dimension (validated against every response)."""
        return self._dimension

    @property
    def configured(self) -> bool:
        """True when an API key is set."""
        return bool(self._api_key)

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed ``texts`` with retries for transient failures (5xx, timeouts, network)."""
        if not texts:
            return []
        attempt = 0
        async with httpx.AsyncClient(
            base_url=self._base_url, timeout=self._timeout, transport=self._transport
        ) as client:
            while True:
                try:
                    return await self._request(client, texts)
                except _TransientProviderError as exc:
                    if attempt >= self._max_retries:
                        raise ProviderError(exc.message) from None
                    await asyncio.sleep(self._retry_base_delay * (2**attempt))
                    attempt += 1

    async def _request(self, client: httpx.AsyncClient, texts: list[str]) -> list[list[float]]:
        """Perform one request and map the response or failure."""
        try:
            response = await client.post(
                _EMBEDDINGS_PATH,
                json={"model": self._model, "input": texts},
                headers={"Authorization": f"Bearer {self._api_key}"},
            )
        except httpx.TimeoutException:
            raise _TransientProviderError("Embedding provider request timed out") from None
        except httpx.HTTPError:
            raise _TransientProviderError("Could not reach the embedding provider") from None
        status = response.status_code
        if status == _HTTP_TOO_MANY_REQUESTS:
            raise ProviderRateLimitedError("Embedding provider rate limit exceeded")
        if status in (_HTTP_UNAUTHORIZED, _HTTP_FORBIDDEN):
            raise ProviderError("Embedding provider rejected the configured credentials")
        if status >= _HTTP_SERVER_ERROR_MIN:
            raise _TransientProviderError(f"Embedding provider error (status {status})")
        if not response.is_success:
            raise ProviderError(f"Embedding provider rejected the request (status {status})")
        return self._parse(response, expected=len(texts))

    def _parse(self, response: httpx.Response, *, expected: int) -> list[list[float]]:
        """Validate and extract vectors (ordered by ``index``) from a success response."""
        try:
            payload: dict[str, Any] = response.json()
            items = sorted(payload["data"], key=lambda item: int(item["index"]))
            vectors = [[float(value) for value in item["embedding"]] for item in items]
        except (ValueError, KeyError, TypeError):
            raise ProviderError("Embedding provider returned a malformed response") from None
        if len(vectors) != expected:
            raise ProviderError("Embedding provider returned an unexpected number of vectors")
        if any(len(vector) != self._dimension for vector in vectors):
            raise ProviderError(
                "Embedding provider returned vectors of an unexpected dimension "
                f"(expected {self._dimension})"
            )
        return vectors


class _TransientProviderError(Exception):
    """Internal marker for failures worth retrying."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message
