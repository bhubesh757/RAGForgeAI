"""LLM providers: Anthropic with a mocked SDK client, local extractive, registry."""

import uuid
from typing import Any, cast

import anthropic
import httpx2
import pytest
from anthropic.types import Message
from pydantic import SecretStr

from app.core.config import Settings
from app.core.errors import (
    ProviderError,
    ProviderNotConfiguredError,
    ProviderRateLimitedError,
    ValidationFailedError,
)
from app.nodes.values import CitationSource, PromptMessage
from app.providers.llm.anthropic import AnthropicLLMProvider
from app.providers.llm.base import LLMRequest
from app.providers.llm.local_extractive import (
    ANSWER_PREFIX,
    LOCAL_EXTRACTIVE_MAX_SOURCES,
    NO_SOURCES_ANSWER,
    LocalExtractiveLLMProvider,
)
from app.providers.llm.registry import get_llm_provider, list_llm_providers

MODEL = "claude-sonnet-5-5"
_API_URL = "https://api.anthropic.com/v1/messages"


def _message(content: list[dict[str, Any]] | None = None, stop_reason: str = "end_turn") -> Message:
    return Message.model_validate(
        {
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": MODEL,
            "content": content
            if content is not None
            else [
                {"type": "thinking", "thinking": "", "signature": "sig"},
                {"type": "text", "text": "Paris is the capital [1]."},
            ],
            "stop_reason": stop_reason,
            "stop_sequence": None,
            "usage": {"input_tokens": 120, "output_tokens": 30},
        }
    )


class _FakeMessages:
    def __init__(self, result: Message | Exception) -> None:
        self.result = result
        self.calls: list[dict[str, Any]] = []

    async def create(self, **kwargs: Any) -> Message:
        self.calls.append(kwargs)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class _FakeClient:
    def __init__(self, result: Message | Exception) -> None:
        self.messages = _FakeMessages(result)


def _provider(
    settings: Settings, result: Message | Exception
) -> tuple[AnthropicLLMProvider, _FakeClient]:
    client = _FakeClient(result)
    configured = settings.model_copy(
        update={"anthropic_api_key": SecretStr("sk-ant-test"), "anthropic_model": MODEL}
    )
    return AnthropicLLMProvider(configured, client=cast(anthropic.AsyncAnthropic, client)), client


def _request() -> LLMRequest:
    return LLMRequest(
        model=MODEL,
        system="SYSTEM RULES",
        messages=[
            PromptMessage(role="user", content="What is the capital of France?"),
            PromptMessage(role="system", content="ignored non-conversation role"),
        ],
        max_tokens=256,
    )


def _status_error(cls: type[anthropic.APIStatusError], status: int) -> anthropic.APIStatusError:
    request = httpx2.Request("POST", _API_URL)
    return cls("upstream says no", response=httpx2.Response(status, request=request), body=None)


async def test_anthropic_success_maps_text_usage_and_params(settings: Settings) -> None:
    provider, client = _provider(settings, _message())
    response = await provider.generate(_request())
    assert response.text == "Paris is the capital [1]."
    assert response.model == MODEL
    assert response.finish_reason == "end_turn"
    assert response.usage is not None
    assert (response.usage.prompt_tokens, response.usage.completion_tokens) == (120, 30)
    assert response.usage.total_tokens == 150
    [call] = client.messages.calls
    assert call["system"] == "SYSTEM RULES"
    assert call["messages"] == [{"role": "user", "content": "What is the capital of France?"}]
    assert call["max_tokens"] == 256
    assert call["model"] == MODEL
    assert "temperature" not in call


@pytest.mark.parametrize(
    ("error", "expected", "fragment"),
    [
        (_status_error(anthropic.RateLimitError, 429), ProviderRateLimitedError, "rate limit"),
        (_status_error(anthropic.AuthenticationError, 401), ProviderError, "credentials"),
        (_status_error(anthropic.PermissionDeniedError, 403), ProviderError, "credentials"),
        (_status_error(anthropic.NotFoundError, 404), ProviderError, "not found"),
        (_status_error(anthropic.BadRequestError, 400), ProviderError, "rejected the request"),
        (_status_error(anthropic.InternalServerError, 500), ProviderError, "status 500"),
        (
            anthropic.APITimeoutError(request=httpx2.Request("POST", _API_URL)),
            ProviderError,
            "timed out",
        ),
        (
            anthropic.APIConnectionError(request=httpx2.Request("POST", _API_URL)),
            ProviderError,
            "connect",
        ),
    ],
)
async def test_anthropic_errors_are_mapped(
    settings: Settings, error: Exception, expected: type[ProviderError], fragment: str
) -> None:
    provider, _ = _provider(settings, error)
    with pytest.raises(expected) as info:
        await provider.generate(_request())
    assert type(info.value) is expected
    assert fragment in info.value.message
    assert "sk-ant-test" not in info.value.message


async def test_anthropic_refusal_is_provider_error(settings: Settings) -> None:
    provider, _ = _provider(settings, _message([], stop_reason="refusal"))
    with pytest.raises(ProviderError, match="declined"):
        await provider.generate(_request())


async def test_anthropic_empty_text_is_provider_error(settings: Settings) -> None:
    empty = _message([{"type": "thinking", "thinking": "", "signature": "s"}], "max_tokens")
    provider, _ = _provider(settings, empty)
    with pytest.raises(ProviderError, match="max_tokens"):
        await provider.generate(_request())


def test_anthropic_info_and_configuration(settings: Settings) -> None:
    provider, _ = _provider(settings, _message())
    info = provider.info()
    assert info.configured
    assert info.default_model == MODEL
    assert info.models[0] == MODEL
    assert len(info.models) == len(set(info.models))
    assert not info.supports_temperature
    assert not AnthropicLLMProvider(settings).configured


def _source(label: int, excerpt: str) -> CitationSource:
    return CitationSource(
        label=label,
        chunk_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        document_name="doc.txt",
        chunk_index=label,
        score=0.9,
        excerpt=excerpt,
    )


async def test_local_extractive_quotes_top_sources_with_labels() -> None:
    sources = [_source(i, f"Excerpt number {i}. ") for i in range(5, 0, -1)]
    request = _request().model_copy(update={"sources": sources})
    response = await LocalExtractiveLLMProvider().generate(request)
    lines = response.text.splitlines()
    assert lines[0] == ANSWER_PREFIX
    assert lines[1:] == [
        f"- Excerpt number {i}. [{i}]" for i in range(1, LOCAL_EXTRACTIVE_MAX_SOURCES + 1)
    ]
    assert response.usage is None


async def test_local_extractive_without_sources_is_honest() -> None:
    response = await LocalExtractiveLLMProvider().generate(_request())
    assert response.text == NO_SOURCES_ANSWER


def test_llm_registry(settings: Settings) -> None:
    infos = {info.id: info for info in list_llm_providers(settings)}
    assert infos["local-extractive"].configured
    assert infos["local-extractive"].local_demo
    assert not infos["anthropic"].configured
    assert get_llm_provider("local-extractive", settings).provider_id == "local-extractive"
    with pytest.raises(ProviderNotConfiguredError):
        get_llm_provider("anthropic", settings)
    with pytest.raises(ValidationFailedError):
        get_llm_provider("missing", settings)
