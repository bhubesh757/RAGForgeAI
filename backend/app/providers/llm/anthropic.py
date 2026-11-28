"""Anthropic (Claude) LLM provider using the official async SDK.

The installed SDK targets Messages API version ``2026-10-21``, which no longer accepts
sampling parameters (``temperature``/``top_p``/``top_k``); this provider therefore
reports ``supports_temperature = False`` and never sends a temperature.
"""

from anthropic import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AsyncAnthropic,
    AuthenticationError,
    BadRequestError,
    NotFoundError,
    PermissionDeniedError,
    RateLimitError,
)
from anthropic.types import MessageParam, TextBlock

from app.core.config import Settings
from app.core.errors import ProviderError, ProviderRateLimitedError
from app.providers.llm.base import LLMProvider, LLMRequest, LLMResponse, LLMUsage

ANTHROPIC_PROVIDER_ID = "anthropic"
_DISPLAY_NAME = "Anthropic Claude"
ANTHROPIC_OFFERED_MODELS = ("claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5")
_REFUSAL_STOP_REASON = "refusal"
_CONVERSATION_ROLES = frozenset({"user", "assistant"})


class AnthropicLLMProvider(LLMProvider):
    """Claude via ``AsyncAnthropic``. Configured only when an API key is set."""

    provider_id = ANTHROPIC_PROVIDER_ID
    display_name = _DISPLAY_NAME
    local_demo = False
    supports_temperature = False

    def __init__(self, settings: Settings, *, client: AsyncAnthropic | None = None) -> None:
        """Create the provider; ``client`` lets tests inject a mocked SDK client."""
        self._api_key = (
            settings.anthropic_api_key.get_secret_value() if settings.anthropic_api_key else ""
        )
        self._default_model = settings.anthropic_model
        self._timeout = settings.provider_timeout_seconds
        self._max_retries = settings.provider_max_retries
        self._client = client

    @property
    def models(self) -> list[str]:
        """The configured default model first, then the other offered models."""
        return [self._default_model] + [
            model for model in ANTHROPIC_OFFERED_MODELS if model != self._default_model
        ]

    @property
    def default_model(self) -> str:
        """Model from ``settings.anthropic_model``."""
        return self._default_model

    @property
    def configured(self) -> bool:
        """True when an API key is set."""
        return bool(self._api_key)

    async def generate(self, request: LLMRequest) -> LLMResponse:
        """Call the Messages API and map SDK errors to provider errors."""
        if self._client is not None:
            return await self._generate_with(self._client, request)
        async with AsyncAnthropic(
            api_key=self._api_key, timeout=self._timeout, max_retries=self._max_retries
        ) as client:
            return await self._generate_with(client, request)

    async def _generate_with(self, client: AsyncAnthropic, request: LLMRequest) -> LLMResponse:
        """Perform the request with ``client``."""
        messages: list[MessageParam] = [
            {"role": "user", "content": message.content}
            if message.role == "user"
            else {"role": "assistant", "content": message.content}
            for message in request.messages
            if message.role in _CONVERSATION_ROLES
        ]
        try:
            response = await client.messages.create(
                model=request.model,
                max_tokens=request.max_tokens,
                system=request.system,
                messages=messages,
            )
        except RateLimitError:
            raise ProviderRateLimitedError("Anthropic rate limit exceeded; retry later") from None
        except (AuthenticationError, PermissionDeniedError):
            raise ProviderError("Anthropic rejected the configured credentials") from None
        except NotFoundError:
            raise ProviderError(f"Anthropic model '{request.model}' was not found") from None
        except BadRequestError as exc:
            raise ProviderError(f"Anthropic rejected the request: {exc.message}") from None
        except APIStatusError as exc:
            raise ProviderError(f"Anthropic API error (status {exc.status_code})") from None
        except APITimeoutError:
            raise ProviderError("Anthropic request timed out") from None
        except APIConnectionError:
            raise ProviderError("Could not connect to Anthropic") from None

        if response.stop_reason == _REFUSAL_STOP_REASON:
            raise ProviderError("The model declined to answer this request")
        text = "".join(
            block.text for block in response.content if isinstance(block, TextBlock)
        ).strip()
        if not text:
            raise ProviderError(
                f"The model returned no text (stop reason: {response.stop_reason}); "
                "consider increasing max_tokens"
            )
        usage = LLMUsage(
            prompt_tokens=response.usage.input_tokens,
            completion_tokens=response.usage.output_tokens,
            total_tokens=response.usage.input_tokens + response.usage.output_tokens,
        )
        return LLMResponse(
            text=text, model=response.model, finish_reason=response.stop_reason, usage=usage
        )
