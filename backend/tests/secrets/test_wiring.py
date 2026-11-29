"""Credentials wired into rag.llm validation, flows, playground, ingestion and search."""

import json
from typing import Any

import httpx
import pytest

from app.observability.redaction import redact
from app.providers.gemini_http import GeminiClient
from tests.api.helpers import API, create_project
from tests.conftest import DrainJobs
from tests.knowledge_bases.helpers import create_kb, kb_url, upload_ok

pytestmark = pytest.mark.integration

RAW = "AIza" + "SyProjectKeyNotReal987654321"
RAW2 = "AIza" + "SyTeamKeyNotRealABCDEFGHIJ"
EMBED_DIMENSION = 768


def _llm_graph(config: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "nodes": [{"id": "llm", "type": "rag.llm", "config": config}],
        "edges": [],
        "viewport": {},
    }


async def issue_codes(
    client: httpx.AsyncClient, headers: dict[str, str], pid: str, config: dict[str, Any]
) -> set[str]:
    flow = await client.post(
        f"{API}/projects/{pid}/flows",
        json={"name": "f", "graph": _llm_graph(config)},
        headers=headers,
    )
    assert flow.status_code == 201, flow.text
    result = await client.post(
        f"{API}/projects/{pid}/flows/{flow.json()['id']}/validate", headers=headers
    )
    assert result.status_code == 200, result.text
    return {i["code"] for i in result.json()["issues"]}


async def _put_secret(
    client: httpx.AsyncClient, headers: dict[str, str], pid: str, name: str, value: str
) -> None:
    r = await client.post(
        f"{API}/projects/{pid}/secrets", json={"name": name, "value": value}, headers=headers
    )
    assert r.status_code == 201, r.text


async def test_llm_node_validation_uses_project_secret(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    pid = await create_project(client, auth_headers)
    gemini = {"provider": "gemini"}
    assert "llm_provider_unavailable" in await issue_codes(client, auth_headers, pid, gemini)
    await _put_secret(client, auth_headers, pid, "GEMINI_API_KEY", RAW)
    codes = await issue_codes(client, auth_headers, pid, gemini)
    assert "llm_provider_unavailable" not in codes
    assert "llm_credential_invalid" not in codes


async def test_llm_node_credential_name_validation(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    pid = await create_project(client, auth_headers)
    missing = {"provider": "gemini", "credential": "TEAM_KEY"}
    assert "llm_credential_invalid" in await issue_codes(client, auth_headers, pid, missing)
    await _put_secret(client, auth_headers, pid, "TEAM_KEY", RAW2)
    codes = await issue_codes(client, auth_headers, pid, missing)
    assert not codes & {"llm_credential_invalid", "llm_provider_unavailable"}
    # flow JSON may hold a credential *name*; a raw value or a raw key field is rejected
    ok = await client.post(
        f"{API}/projects/{pid}/flows",
        json={"name": "g", "graph": _llm_graph(missing)},
        headers=auth_headers,
    )
    assert ok.status_code == 201
    raw_value = await client.post(
        f"{API}/projects/{pid}/flows",
        json={"name": "h", "graph": _llm_graph({"credential": RAW})},
        headers=auth_headers,
    )
    assert raw_value.status_code == 422
    assert RAW not in raw_value.text
    raw_key = await client.post(
        f"{API}/projects/{pid}/flows",
        json={"name": "i", "graph": _llm_graph({"provider": "gemini", "api_key": RAW})},
        headers=auth_headers,
    )
    assert raw_key.status_code == 422
    assert RAW not in raw_key.text


def test_redaction_keeps_credential_reference_but_hides_real_secrets() -> None:
    out = redact({"credential": "TEAM_KEY", "api_key": RAW, "access_token": "t", "max_tokens": 5})
    assert out == {
        "credential": "TEAM_KEY",
        "api_key": "***",
        "access_token": "***",
        "max_tokens": 5,
    }


class GeminiMock:
    """Records the API key header of every Gemini request and answers deterministically."""

    def __init__(self) -> None:
        self.keys: list[str] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.keys.append(request.headers["x-goog-api-key"])
        if request.url.path.endswith(":batchEmbedContents"):
            count = len(json.loads(request.content)["requests"])
            return httpx.Response(
                200, json={"embeddings": [{"values": [0.5] * EMBED_DIMENSION}] * count}
            )
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {"parts": [{"text": "Refunds take five days [1]."}]},
                        "finishReason": "STOP",
                    }
                ],
                "usageMetadata": {
                    "promptTokenCount": 3,
                    "candidatesTokenCount": 2,
                    "totalTokenCount": 5,
                },
            },
        )


@pytest.fixture
def gemini_mock(monkeypatch: pytest.MonkeyPatch) -> GeminiMock:
    mock = GeminiMock()
    original = GeminiClient.__init__

    def patched(self: GeminiClient, settings: Any, **kwargs: Any) -> None:
        kwargs["transport"] = httpx.MockTransport(mock.handler)
        original(self, settings, **kwargs)

    monkeypatch.setattr(GeminiClient, "__init__", patched)
    return mock


async def test_playground_and_embeddings_use_project_gemini_key(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    drain_jobs: DrainJobs,
    gemini_mock: GeminiMock,
) -> None:
    pid = await create_project(client, auth_headers)
    # Without a key the gemini embedding provider cannot be used for a KB.
    refused = await client.post(
        f"{API}/projects/{pid}/knowledge-bases",
        json={"name": "kb", "embedding_provider": "gemini"},
        headers=auth_headers,
    )
    assert refused.status_code == 422
    await _put_secret(client, auth_headers, pid, "GEMINI_API_KEY", RAW)
    kb = await create_kb(client, auth_headers, pid, embedding_provider="gemini")
    await upload_ok(
        client, auth_headers, pid, kb["id"], "policy.txt", b"Refunds take five days to process."
    )
    await drain_jobs()
    doc = (await client.get(f"{kb_url(pid, kb['id'])}/documents", headers=auth_headers)).json()
    assert doc["items"][0]["status"] == "indexed", doc

    search = await client.post(
        f"{kb_url(pid, kb['id'])}/search", json={"query": "refund time"}, headers=auth_headers
    )
    assert search.status_code == 200, search.text

    session = (
        await client.post(
            f"{API}/projects/{pid}/playground/sessions",
            json={"knowledge_base_id": kb["id"]},
            headers=auth_headers,
        )
    ).json()
    asked = await client.post(
        f"{API}/projects/{pid}/playground/sessions/{session['id']}/messages",
        json={
            "question": "How long do refunds take?",
            "knowledge_base_id": kb["id"],
            "config": {"llm_provider": "gemini"},
        },
        headers=auth_headers,
    )
    assert asked.status_code == 202, asked.text
    await drain_jobs()
    messages = (
        await client.get(
            f"{API}/projects/{pid}/playground/sessions/{session['id']}/messages",
            headers=auth_headers,
        )
    ).json()["items"]
    assistant = messages[1]
    assert assistant["status"] == "complete", assistant
    assert assistant["content"] == "Refunds take five days [1]."
    assert gemini_mock.keys
    assert set(gemini_mock.keys) == {RAW}
    assert RAW not in json.dumps(messages)


async def test_playground_explicit_credential(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    drain_jobs: DrainJobs,
    gemini_mock: GeminiMock,
) -> None:
    pid = await create_project(client, auth_headers)
    await _put_secret(client, auth_headers, pid, "GEMINI_API_KEY", RAW)
    await _put_secret(client, auth_headers, pid, "TEAM_KEY", RAW2)
    kb = await create_kb(client, auth_headers, pid)  # local-hash embeddings
    await upload_ok(client, auth_headers, pid, kb["id"], "p.txt", b"Refunds take five days.")
    await drain_jobs()
    session = (
        await client.post(
            f"{API}/projects/{pid}/playground/sessions", json={}, headers=auth_headers
        )
    ).json()
    url = f"{API}/projects/{pid}/playground/sessions/{session['id']}/messages"
    bad = await client.post(
        url,
        json={"question": "q", "knowledge_base_id": kb["id"], "config": {"credential": "bad name"}},
        headers=auth_headers,
    )
    assert bad.status_code == 422
    asked = await client.post(
        url,
        json={
            "question": "Refund time?",
            "knowledge_base_id": kb["id"],
            "config": {"llm_provider": "gemini", "credential": "TEAM_KEY"},
        },
        headers=auth_headers,
    )
    assert asked.status_code == 202, asked.text
    await drain_jobs()
    assert set(gemini_mock.keys) == {RAW2}
