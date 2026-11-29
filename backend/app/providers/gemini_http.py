"""Google Gemini REST transport shared by the Gemini LLM and embedding providers.

Handles the API-key header, timeouts, retries with exponential backoff for transient
failures (5xx, timeouts, network errors), waits out short rate limits (429, honouring the
server's ``retryDelay`` / ``Retry-After`` up to a configured cap) and maps HTTP failures to
client-safe provider errors. The API key is sent only in a header and never appears in errors.
"""

import asyncio
import re
from typing import Any

import httpx

from app.core.config import Settings
from app.core.errors import ProviderError, ProviderRateLimitedError

_API_KEY_HEADER = "x-goog-api-key"
DEFAULT_RETRY_BASE_DELAY_SECONDS = 0.5
_HTTP_TOO_MANY_REQUESTS = 429
_HTTP_UNAUTHORIZED = 401
_HTTP_FORBIDDEN = 403
_HTTP_SERVER_ERROR_MIN = 500
_RETRY_DELAY_PATTERN = re.compile(r"^(\d+(?:\.\d+)?)s$")


class GeminiClient:
    """Posts JSON to Gemini ``models/<model>:<method>`` endpoints."""

    def __init__(
        self,
        settings: Settings,
        *,
        purpose: str,
        transport: httpx.AsyncBaseTransport | None = None,
        retry_base_delay_seconds: float = DEFAULT_RETRY_BASE_DELAY_SECONDS,
    ) -> None:
        """Create a client from settings.

        ``purpose`` (e.g. "LLM", "Embedding") prefixes error messages. ``transport`` lets
        tests inject :class:`httpx.MockTransport`.
        """
        self._api_key = (
            settings.gemini_api_key.get_secret_value() if settings.gemini_api_key else ""
        )
        self._base_url = settings.gemini_base_url.rstrip("/")
        self._timeout = settings.provider_timeout_seconds
        self._max_retries = settings.provider_max_retries
        self._purpose = purpose
        self._transport = transport
        self._retry_base_delay = retry_base_delay_seconds
        self._rate_limit_max_wait = settings.gemini_rate_limit_max_wait_seconds

    @property
    def configured(self) -> bool:
        """True when an API key is set."""
        return bool(self._api_key)

    async def post(self, model: str, method: str, body: dict[str, Any]) -> dict[str, Any]:
        """POST ``body`` to ``models/{model}:{method}`` and return the JSON response."""
        attempt = 0
        async with httpx.AsyncClient(
            base_url=self._base_url, timeout=self._timeout, transport=self._transport
        ) as client:
            while True:
                try:
                    return await self._request(client, f"/models/{model}:{method}", body)
                except _RateLimitedError as exc:
                    # Wait out short per-minute quotas; give up on long (e.g. daily) ones.
                    delay = exc.retry_after or self._retry_base_delay * (2**attempt)
                    if attempt >= self._max_retries or delay > self._rate_limit_max_wait:
                        raise ProviderRateLimitedError(exc.message) from None
                    await asyncio.sleep(delay)
                    attempt += 1
                except _TransientError as exc:
                    if attempt >= self._max_retries:
                        raise ProviderError(exc.message) from None
                    await asyncio.sleep(self._retry_base_delay * (2**attempt))
                    attempt += 1

    async def _request(
        self, client: httpx.AsyncClient, path: str, body: dict[str, Any]
    ) -> dict[str, Any]:
        """Perform one request and map failures."""
        label = f"{self._purpose} provider (Gemini)"
        try:
            response = await client.post(path, json=body, headers={_API_KEY_HEADER: self._api_key})
        except httpx.TimeoutException:
            raise _TransientError(f"{label} request timed out") from None
        except httpx.HTTPError:
            raise _TransientError(f"Could not reach the {label}") from None
        status = response.status_code
        if status == _HTTP_TOO_MANY_REQUESTS:
            raise _RateLimitedError(f"{label} rate limit exceeded", _retry_after(response))
        if status in (_HTTP_UNAUTHORIZED, _HTTP_FORBIDDEN):
            raise ProviderError(f"{label} rejected the configured credentials")
        if status >= _HTTP_SERVER_ERROR_MIN:
            raise _TransientError(f"{label} error (status {status})")
        if not response.is_success:
            raise ProviderError(f"{label} rejected the request (status {status})")
        try:
            payload = response.json()
        except ValueError:
            raise ProviderError(f"{label} returned a malformed response") from None
        if not isinstance(payload, dict):
            raise ProviderError(f"{label} returned a malformed response")
        return payload


class _TransientError(Exception):
    """Internal marker for failures worth retrying."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class _RateLimitedError(Exception):
    """Internal marker for HTTP 429, with the server-suggested delay when known."""

    def __init__(self, message: str, retry_after: float | None) -> None:
        super().__init__(message)
        self.message = message
        self.retry_after = retry_after


def _retry_after(response: httpx.Response) -> float | None:
    """Seconds to wait from ``Retry-After`` or Gemini's ``RetryInfo.retryDelay`` (e.g. "17s")."""
    header = response.headers.get("retry-after")
    if header:
        try:
            return float(header)
        except ValueError:
            pass
    try:
        details = response.json().get("error", {}).get("details", [])
    except (ValueError, AttributeError):
        return None
    for detail in details if isinstance(details, list) else []:
        delay = detail.get("retryDelay") if isinstance(detail, dict) else None
        match = _RETRY_DELAY_PATTERN.match(delay) if isinstance(delay, str) else None
        if match:
            return float(match.group(1))
    return None
