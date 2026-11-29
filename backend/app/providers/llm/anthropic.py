"""Anthropic (Claude) LLM provider using the official async SDK.

The installed SDK targets Messages API version ``2026-10-21``, which no longer accepts
sampling parameters (``temperature``/``top_p``/``top_k``); this provider therefore
reports ``supports_temperature = False`` and never sends a temperature.
"""

from typing import Any, cast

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
from anthropic.types import (
    ContentBlockParam,
    Message,
    MessageParam,
    TextBlock,
    ToolParam,
    ToolUseBlock,
)

from app.core.config import Settings
from app.core.errors import ProviderError, ProviderRateLimitedError
from app.providers.llm.base import (
    AgentMessage,
    AgentRole,
    LLMProvider,
    LLMRequest,
    LLMResponse,
    LLMUsage,
    ToolCall,
    ToolCallingRequest,
    ToolCallingResponse,
)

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
    supports_tools = True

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
        messages: list[MessageParam] = [
            {"role": "user", "content": message.content}
            if message.role == "user"
            else {"role": "assistant", "content": message.content}
            for message in request.messages
            if message.role in _CONVERSATION_ROLES
        ]
        response = await self._create(
            model=request.model,
            max_tokens=request.max_tokens,
            system=request.system,
            messages=messages,
        )
        if response.stop_reason == _REFUSAL_STOP_REASON:
            raise ProviderError("The model declined to answer this request")
        text = _text_of(response)
        if not text:
            raise ProviderError(
                f"The model returned no text (stop reason: {response.stop_reason}); "
                "consider increasing max_tokens"
            )
        return LLMResponse(
            text=text,
            model=response.model,
            finish_reason=response.stop_reason,
            usage=_usage(response),
        )

    async def generate_with_tools(self, request: ToolCallingRequest) -> ToolCallingResponse:
        """One Messages API turn with ``tools``; maps ``tool_use`` / ``tool_result`` blocks."""
        tools: list[ToolParam] = [
            {"name": tool.name, "description": tool.description, "input_schema": tool.parameters}
            for tool in request.tools
        ]
        kwargs: dict[str, Any] = {"tools": tools} if tools else {}
        response = await self._create(
            model=request.model,
            max_tokens=request.max_tokens,
            system=request.system,
            messages=[_message_param(message) for message in request.messages],
            **kwargs,
        )
        if response.stop_reason == _REFUSAL_STOP_REASON:
            raise ProviderError("The model declined to answer this request")
        calls = [
            ToolCall(id=block.id, name=block.name, arguments=dict(block.input))
            for block in response.content
            if isinstance(block, ToolUseBlock)
        ]
        text = _text_of(response)
        if not text and not calls:
            raise ProviderError(
                f"The model returned neither text nor a tool call "
                f"(stop reason: {response.stop_reason}); consider increasing max_tokens"
            )
        return ToolCallingResponse(
            text=text,
            tool_calls=calls,
            model=response.model,
            finish_reason=response.stop_reason,
            usage=_usage(response),
        )

    async def _create(self, **kwargs: Any) -> Message:
        """``messages.create`` with SDK errors mapped to client-safe provider errors."""
        if self._client is not None:
            return await _create_with(self._client, kwargs)
        async with AsyncAnthropic(
            api_key=self._api_key, timeout=self._timeout, max_retries=self._max_retries
        ) as client:
            return await _create_with(client, kwargs)


async def _create_with(client: AsyncAnthropic, kwargs: dict[str, Any]) -> Message:
    """Perform the request with ``client``."""
    model = kwargs.get("model")
    try:
        return cast(Message, await client.messages.create(**kwargs))
    except RateLimitError:
        raise ProviderRateLimitedError("Anthropic rate limit exceeded; retry later") from None
    except (AuthenticationError, PermissionDeniedError):
        raise ProviderError("Anthropic rejected the configured credentials") from None
    except NotFoundError:
        raise ProviderError(f"Anthropic model '{model}' was not found") from None
    except BadRequestError as exc:
        raise ProviderError(f"Anthropic rejected the request: {exc.message}") from None
    except APIStatusError as exc:
        raise ProviderError(f"Anthropic API error (status {exc.status_code})") from None
    except APITimeoutError:
        raise ProviderError("Anthropic request timed out") from None
    except APIConnectionError:
        raise ProviderError("Could not connect to Anthropic") from None


def _text_of(response: Message) -> str:
    return "".join(block.text for block in response.content if isinstance(block, TextBlock)).strip()


def _usage(response: Message) -> LLMUsage:
    return LLMUsage(
        prompt_tokens=response.usage.input_tokens,
        completion_tokens=response.usage.output_tokens,
        total_tokens=response.usage.input_tokens + response.usage.output_tokens,
    )


def _message_param(message: AgentMessage) -> MessageParam:
    """Map a provider-neutral message onto an Anthropic ``MessageParam``."""
    if message.role is AgentRole.TOOL:
        return {
            "role": "user",
            "content": [
                {
                    "type": "tool_result",
                    "tool_use_id": result.call_id,
                    "content": result.content,
                    "is_error": result.is_error,
                }
                for result in message.tool_results
            ],
        }
    if message.role is AgentRole.USER:
        return {"role": "user", "content": message.content}
    blocks: list[ContentBlockParam] = []
    if message.content:
        blocks.append({"type": "text", "text": message.content})
    blocks.extend(
        {"type": "tool_use", "id": call.id, "name": call.name, "input": call.arguments}
        for call in message.tool_calls
    )
    return {"role": "assistant", "content": blocks}
