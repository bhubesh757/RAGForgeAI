"""Embedding providers: local-hash determinism/similarity, OpenAI error mapping, registry."""

import json
import math
import uuid

import httpx
import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.core.errors import (
    ProviderError,
    ProviderNotConfiguredError,
    ProviderRateLimitedError,
    ValidationFailedError,
)
from app.db.models import KnowledgeBase
from app.providers.embeddings.local_hash import LOCAL_HASH_MODEL, LocalHashEmbeddingProvider
from app.providers.embeddings.openai import OpenAIEmbeddingProvider
from app.providers.embeddings.registry import (
    get_embedding_provider,
    get_embedding_provider_for_kb,
    list_embedding_providers,
)

DIMENSION = 8


def _cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


async def test_local_hash_is_deterministic_and_normalized() -> None:
    provider = LocalHashEmbeddingProvider(384)
    [first] = await provider.embed(["The quick brown fox"])
    [second] = await LocalHashEmbeddingProvider(384).embed(["The quick brown fox"])
    assert first == second
    assert len(first) == 384
    assert math.isclose(math.sqrt(sum(v * v for v in first)), 1.0)


async def test_local_hash_similarity_tracks_lexical_overlap() -> None:
    provider = LocalHashEmbeddingProvider(384)
    query, related, unrelated = await provider.embed(
        [
            "How do I reset my password?",
            "To reset your password, open settings and choose reset password.",
            "Quarterly revenue grew in the European market.",
        ]
    )
    assert _cosine(query, related) > _cosine(query, unrelated)
    assert _cosine(query, related) > 0.2
    [same] = await provider.embed(["How do I reset my password?"])
    assert math.isclose(_cosine(query, same), 1.0)


async def test_local_hash_case_insensitive_and_handles_symbols() -> None:
    provider = LocalHashEmbeddingProvider(64)
    upper, lower, symbols = await provider.embed(["HELLO World", "hello world", "--- !!!"])
    assert upper == lower
    assert any(symbols)


async def test_local_hash_rejects_blank_text() -> None:
    with pytest.raises(ValueError, match="non-whitespace"):
        await LocalHashEmbeddingProvider(64).embed(["   "])


def _openai(settings: Settings, handler, **overrides) -> OpenAIEmbeddingProvider:
    configured = settings.model_copy(
        update={
            "openai_api_key": SecretStr("sk-test"),
            "openai_embedding_dimension": DIMENSION,
            "provider_max_retries": 2,
            **overrides,
        }
    )
    return OpenAIEmbeddingProvider(
        configured, transport=httpx.MockTransport(handler), retry_base_delay_seconds=0
    )


def _vectors_response(request: httpx.Request) -> httpx.Response:
    body = json.loads(request.content)
    data = [{"index": i, "embedding": [float(i)] * DIMENSION} for i in range(len(body["input"]))]
    return httpx.Response(200, json={"data": list(reversed(data))})


async def test_openai_success_orders_by_index_and_sends_auth(settings: Settings) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return _vectors_response(request)

    vectors = await _openai(settings, handler).embed(["a", "b", "c"])
    assert [vector[0] for vector in vectors] == [0.0, 1.0, 2.0]
    assert seen[0].headers["Authorization"] == "Bearer sk-test"
    assert seen[0].url.path.endswith("/embeddings")
    assert json.loads(seen[0].content)["model"] == settings.openai_embedding_model


async def test_openai_empty_input_makes_no_request(settings: Settings) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("no request expected")

    assert await _openai(settings, handler).embed([]) == []


async def test_openai_rate_limit_maps_to_rate_limited_error(settings: Settings) -> None:
    provider = _openai(settings, lambda _r: httpx.Response(429, json={"error": "slow down"}))
    with pytest.raises(ProviderRateLimitedError):
        await provider.embed(["a"])


@pytest.mark.parametrize("status", [401, 403])
async def test_openai_auth_failure_is_provider_error_without_key(
    settings: Settings, status: int
) -> None:
    provider = _openai(settings, lambda _r: httpx.Response(status))
    with pytest.raises(ProviderError) as info:
        await provider.embed(["a"])
    assert "credentials" in info.value.message
    assert "sk-test" not in info.value.message


async def test_openai_client_error_not_retried(settings: Settings) -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(400)

    with pytest.raises(ProviderError, match="status 400"):
        await _openai(settings, handler).embed(["a"])
    assert calls == 1


async def test_openai_server_errors_retried_then_succeed(settings: Settings) -> None:
    responses = iter([httpx.Response(503), httpx.Response(500)])

    def handler(request: httpx.Request) -> httpx.Response:
        return next(responses, None) or _vectors_response(request)

    assert len(await _openai(settings, handler).embed(["a"])) == 1


async def test_openai_server_errors_exhaust_retries(settings: Settings) -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(502)

    with pytest.raises(ProviderError, match="status 502"):
        await _openai(settings, handler).embed(["a"])
    assert calls == 3


async def test_openai_timeouts_map_to_provider_error(settings: Settings) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    with pytest.raises(ProviderError, match="timed out"):
        await _openai(settings, handler, provider_max_retries=0).embed(["a"])


async def test_openai_connection_errors_map_to_provider_error(settings: Settings) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(ProviderError, match="reach"):
        await _openai(settings, handler, provider_max_retries=0).embed(["a"])


@pytest.mark.parametrize(
    "payload",
    [
        {"nothing": []},
        {"data": [{"index": 0, "embedding": [1.0] * (DIMENSION - 1)}]},
        {"data": []},
        {"data": [{"index": 0, "embedding": ["x"] * DIMENSION}]},
    ],
)
async def test_openai_malformed_responses_rejected(settings: Settings, payload: dict) -> None:
    provider = _openai(settings, lambda _r: httpx.Response(200, json=payload))
    with pytest.raises(ProviderError):
        await provider.embed(["a"])


def test_registry_lists_providers_without_secrets(settings: Settings) -> None:
    configured = settings.model_copy(update={"openai_api_key": SecretStr("sk-secret")})
    infos = {info.id: info for info in list_embedding_providers(configured)}
    assert infos["local-hash"].configured
    assert infos["local-hash"].local_demo
    assert infos["local-hash"].model == LOCAL_HASH_MODEL
    assert infos["openai"].configured
    assert "sk-secret" not in str([info.model_dump() for info in infos.values()])
    assert not {i.id: i for i in list_embedding_providers(settings)}["openai"].configured


def test_registry_errors(settings: Settings) -> None:
    with pytest.raises(ValidationFailedError):
        get_embedding_provider("nope", settings)
    with pytest.raises(ProviderNotConfiguredError):
        get_embedding_provider("openai", settings)
    assert get_embedding_provider("local-hash", settings).dimension == (
        settings.local_hash_embedding_dimension
    )


def test_kb_provider_mismatch_is_refused(settings: Settings) -> None:
    kb = KnowledgeBase(
        id=uuid.uuid4(),
        embedding_provider="local-hash",
        embedding_model=LOCAL_HASH_MODEL,
        embedding_dimension=settings.local_hash_embedding_dimension,
    )
    assert get_embedding_provider_for_kb(kb, settings).provider_id == "local-hash"
    kb.embedding_dimension = settings.local_hash_embedding_dimension + 1
    with pytest.raises(ProviderNotConfiguredError, match="dimensions"):
        get_embedding_provider_for_kb(kb, settings)
