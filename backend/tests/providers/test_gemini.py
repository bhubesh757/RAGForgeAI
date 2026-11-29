"""Gemini LLM + embedding providers against a mocked HTTP transport (no network)."""

import json
from typing import Any

import httpx
import pytest

from app.core.config import Settings
from app.core.errors import ProviderError, ProviderNotConfiguredError, ProviderRateLimitedError
from app.nodes.values import PromptMessage
from app.providers.embeddings.gemini import GeminiEmbeddingProvider
from app.providers.embeddings.registry import list_embedding_providers
from app.providers.llm.base import LLMRequest
from app.providers.llm.gemini import GeminiLLMProvider
from app.providers.llm.registry import get_llm_provider, list_llm_providers

API_KEY = "gemini-test-key-not-real"


def _settings(**overrides: Any) -> Settings:
    return Settings(gemini_api_key=API_KEY, provider_max_retries=2, **overrides)


def _request(temperature: float | None = None) -> LLMRequest:
    return LLMRequest(
        model="gemini-2.5-flash",
        system="Answer only from sources.",
        messages=[
            PromptMessage(role="user", content="Hi"),
            PromptMessage(role="assistant", content="Hello"),
            PromptMessage(role="user", content="Vacation days?"),
        ],
        max_tokens=256,
        temperature=temperature,
    )


def _ok_generation(text: str = "25 days [1].") -> dict[str, Any]:
    return {
        "candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": "STOP"}],
        "usageMetadata": {"promptTokenCount": 40, "candidatesTokenCount": 6, "totalTokenCount": 46},
        "modelVersion": "gemini-2.5-flash-001",
    }


async def test_generate_maps_request_and_response() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=_ok_generation())

    provider = GeminiLLMProvider(_settings(), transport=httpx.MockTransport(handler))
    response = await provider.generate(_request(temperature=0.3))

    assert response.text == "25 days [1]."
    assert response.model == "gemini-2.5-flash-001"
    assert response.finish_reason == "STOP"
    assert response.usage is not None
    assert response.usage.total_tokens == 46
    sent = seen[0]
    assert sent.url.path.endswith("/models/gemini-2.5-flash:generateContent")
    assert sent.headers["x-goog-api-key"] == API_KEY
    assert API_KEY not in str(sent.url)
    body = json.loads(sent.content)
    assert body["systemInstruction"]["parts"][0]["text"] == "Answer only from sources."
    assert [c["role"] for c in body["contents"]] == ["user", "model", "user"]
    # Thinking headroom is added on top of the answer budget (Gemini counts thoughts against it).
    assert body["generationConfig"] == {
        "maxOutputTokens": 256 + 2048,
        "temperature": 0.3,
        "thinkingConfig": {"thinkingLevel": "low"},
    }


async def test_temperature_omitted_when_unset() -> None:
    bodies: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json=_ok_generation())

    provider = GeminiLLMProvider(_settings(), transport=httpx.MockTransport(handler))
    await provider.generate(_request())
    assert "temperature" not in bodies[0]["generationConfig"]


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ({"promptFeedback": {"blockReason": "SAFETY"}}, "blocked"),
        ({"candidates": [{"content": {"parts": []}, "finishReason": "SAFETY"}]}, "no text"),
        ({"unexpected": True}, "malformed"),
    ],
)
async def test_blocked_empty_or_malformed_outputs_are_errors(
    payload: dict[str, Any], message: str
) -> None:
    provider = GeminiLLMProvider(
        _settings(), transport=httpx.MockTransport(lambda _: httpx.Response(200, json=payload))
    )
    with pytest.raises(ProviderError, match=message):
        await provider.generate(_request())


async def test_usage_is_none_when_not_reported() -> None:
    payload = _ok_generation()
    del payload["usageMetadata"]
    provider = GeminiLLMProvider(
        _settings(), transport=httpx.MockTransport(lambda _: httpx.Response(200, json=payload))
    )
    assert (await provider.generate(_request())).usage is None


@pytest.mark.parametrize(
    ("status", "error"),
    [(429, ProviderRateLimitedError), (401, ProviderError), (400, ProviderError)],
)
async def test_http_errors_are_mapped_without_leaking_key(
    status: int, error: type[ProviderError]
) -> None:
    provider = GeminiLLMProvider(
        _settings(), transport=httpx.MockTransport(lambda _: httpx.Response(status, json={}))
    )
    with pytest.raises(error) as caught:
        await provider.generate(_request())
    assert API_KEY not in str(caught.value)


async def test_server_errors_are_retried_then_succeed() -> None:
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(503) if calls < 3 else httpx.Response(200, json=_ok_generation())

    provider = GeminiLLMProvider(
        _settings(), transport=httpx.MockTransport(handler), retry_base_delay_seconds=0
    )
    assert (await provider.generate(_request())).text
    assert calls == 3


async def test_server_errors_exhaust_retries() -> None:
    provider = GeminiLLMProvider(
        _settings(),
        transport=httpx.MockTransport(lambda _: httpx.Response(500)),
        retry_base_delay_seconds=0,
    )
    with pytest.raises(ProviderError, match="status 500"):
        await provider.generate(_request())


async def test_embeddings_batch_and_validate_dimension() -> None:
    dimension = 768
    batch_sizes: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        batch_sizes.append(len(body["requests"]))
        assert body["requests"][0]["outputDimensionality"] == dimension
        assert request.url.path.endswith("/models/gemini-embedding-001:batchEmbedContents")
        return httpx.Response(
            200, json={"embeddings": [{"values": [0.1] * dimension} for _ in body["requests"]]}
        )

    provider = GeminiEmbeddingProvider(_settings(), transport=httpx.MockTransport(handler))
    vectors = await provider.embed([f"text {i}" for i in range(150)])
    assert len(vectors) == 150
    assert batch_sizes == [100, 50]
    assert await provider.embed([]) == []


async def test_embeddings_wrong_dimension_is_error() -> None:
    provider = GeminiEmbeddingProvider(
        _settings(),
        transport=httpx.MockTransport(
            lambda _: httpx.Response(200, json={"embeddings": [{"values": [0.1, 0.2]}]})
        ),
    )
    with pytest.raises(ProviderError, match="dimension"):
        await provider.embed(["one"])


def test_registries_list_gemini_and_report_configuration() -> None:
    unconfigured = Settings(gemini_api_key=None)
    llm = {p.id: p for p in list_llm_providers(unconfigured)}["gemini"]
    assert llm.configured is False
    assert llm.supports_temperature is True
    assert llm.local_demo is False
    embedding = {p.id: p for p in list_embedding_providers(unconfigured)}["gemini"]
    assert embedding.dimension == unconfigured.gemini_embedding_dimension
    with pytest.raises(ProviderNotConfiguredError):
        get_llm_provider("gemini", unconfigured)
    assert get_llm_provider("gemini", _settings()).configured is True


async def test_thinking_can_be_disabled_by_settings() -> None:
    bodies: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json=_ok_generation())

    provider = GeminiLLMProvider(
        _settings(gemini_thinking_level=None, gemini_thinking_headroom_tokens=0),
        transport=httpx.MockTransport(handler),
    )
    await provider.generate(_request(temperature=0.3))
    assert bodies[0]["generationConfig"] == {"maxOutputTokens": 256, "temperature": 0.3}


def _rate_limited(delay: str) -> httpx.Response:
    return httpx.Response(
        429,
        json={
            "error": {
                "code": 429,
                "details": [
                    {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": delay}
                ],
            }
        },
    )


async def test_short_rate_limit_is_waited_out_and_retried() -> None:
    calls: list[int] = []

    def handler(_: httpx.Request) -> httpx.Response:
        calls.append(1)
        return (
            _rate_limited("0.01s")
            if len(calls) == 1
            else httpx.Response(200, json=_ok_generation())
        )

    provider = GeminiLLMProvider(_settings(), transport=httpx.MockTransport(handler))
    assert (await provider.generate(_request())).text == "25 days [1]."
    assert len(calls) == 2


async def test_long_rate_limit_fails_fast() -> None:
    calls: list[int] = []

    def handler(_: httpx.Request) -> httpx.Response:
        calls.append(1)
        return _rate_limited("3600s")

    provider = GeminiLLMProvider(_settings(), transport=httpx.MockTransport(handler))
    with pytest.raises(ProviderRateLimitedError):
        await provider.generate(_request())
    assert len(calls) == 1
