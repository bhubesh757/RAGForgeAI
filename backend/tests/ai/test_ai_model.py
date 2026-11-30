"""AI builder + Copilot with a (fake) real model: JSON parsing, repair, tool loop."""

import json
from typing import Any

import httpx
import pytest

from app.ai.code_generator import compiles
from app.providers.llm.base import AgentRole, ToolCall, ToolCallingRequest, ToolCallingResponse
from tests.ai.support import FakeProvider, use_provider
from tests.ai.test_ai_demo import ai_url
from tests.knowledge_bases.helpers import API, create_kb, create_project

pytestmark = pytest.mark.integration


def _rag_answer(kb_id: str, *, wire_kb: bool = True) -> str:
    edges = [
        {
            "source": "question",
            "source_port": "text",
            "target": "retriever",
            "target_port": "query",
        },
        {
            "source": "question",
            "source_port": "text",
            "target": "prompt",
            "target_port": "question",
        },
        {
            "source": "retriever",
            "source_port": "retrieval",
            "target": "prompt",
            "target_port": "retrieval",
        },
        {"source": "prompt", "source_port": "prompt", "target": "llm", "target_port": "prompt"},
        {"source": "llm", "source_port": "answer", "target": "answer", "target_port": "value"},
    ]
    if wire_kb:
        edges.append(
            {
                "source": "kb",
                "source_port": "knowledge_base",
                "target": "retriever",
                "target_port": "knowledge_base",
            }
        )
    answer = {
        "name": "Handbook Q&A",
        "description": "Answers from the handbook",
        "explanation": "Retrieves chunks and answers with citations.",
        "nodes": [
            {"id": "question", "type": "core.input", "config": {"name": "question"}},
            {"id": "kb", "type": "rag.knowledge_base", "config": {"knowledge_base_id": kb_id}},
            {"id": "retriever", "type": "rag.retriever", "config": {"top_k": 4}},
            {"id": "prompt", "type": "rag.prompt_template", "config": {}},
            {
                "id": "llm",
                "type": "rag.llm",
                "label": "LLM",
                "config": {"credential": "sk-not-a-real-key", "api_key": "x", "provider": "x"},
                "position": {"x": 1, "y": 2},
                "bogus": True,
            },
            {"id": "answer", "type": "core.output", "config": {"name": "answer"}},
        ],
        "edges": edges,
    }
    return "Here you go:\n```json\n" + json.dumps(answer) + "\n```"


async def test_generate_flow_with_model_creates_valid_v1(
    client: httpx.AsyncClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    project_id = await create_project(client, auth_headers)
    kb = await create_kb(client, auth_headers, project_id, name="Handbook")
    provider = FakeProvider(texts=[_rag_answer(kb["id"])])
    use_provider(monkeypatch, provider)

    status = await client.get(ai_url(project_id, "status"), headers=auth_headers)
    assert status.json() == {"provider": "fake", "model": "fake-1", "local_demo": False}

    response = await client.post(
        ai_url(project_id, "flows/generate"),
        json={"prompt": "Q&A over the handbook", "knowledge_base_ids": [kb["id"]]},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["provider"] == "fake"
    assert body["local_demo"] is False
    assert body["name"] == "Handbook Q&A"
    assert body["issues"] == []
    assert body["flow"]["latest_version"] == 1
    llm = next(n for n in body["graph"]["nodes"] if n["id"] == "llm")
    assert llm["config"] == {}  # credential / secret-like / provider keys are dropped
    columns = {n["id"]: n["position"]["x"] for n in body["graph"]["nodes"]}
    assert columns["question"] == columns["kb"] == 0
    assert columns["question"] < columns["retriever"] < columns["prompt"] < columns["llm"]
    assert columns["llm"] < columns["answer"]
    assert all(edge["id"] for edge in body["graph"]["edges"])
    # Exactly one model call; the prompt carried the catalog, the KB and the request.
    assert len(provider.requests) == 1
    request = provider.requests[0]
    assert "rag.retriever" in request.system
    assert "knowledge_base_id: uuid REQUIRED" in request.system
    assert kb["id"] in request.messages[0].content
    assert "Q&A over the handbook" in request.messages[0].content


async def test_generate_flow_repairs_invalid_first_answer(
    client: httpx.AsyncClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    project_id = await create_project(client, auth_headers)
    kb = await create_kb(client, auth_headers, project_id)
    provider = FakeProvider(texts=[_rag_answer(kb["id"], wire_kb=False), _rag_answer(kb["id"])])
    use_provider(monkeypatch, provider)
    response = await client.post(
        ai_url(project_id, "flows/generate"),
        json={"prompt": "RAG", "create": False},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["issues"] == []
    assert response.json()["flow"] is None
    assert len(provider.requests) == 2
    assert "missing_required_input" in provider.requests[1].messages[0].content


async def test_generate_flow_reports_remaining_issues(
    client: httpx.AsyncClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    project_id = await create_project(client, auth_headers)
    kb = await create_kb(client, auth_headers, project_id)
    bad = _rag_answer(kb["id"], wire_kb=False)
    use_provider(monkeypatch, FakeProvider(texts=[bad, bad]))
    response = await client.post(
        ai_url(project_id, "flows/generate"), json={"prompt": "RAG"}, headers=auth_headers
    )
    body = response.json()
    assert any(i["code"] == "missing_required_input" for i in body["issues"])
    assert body["flow"]["latest_version"] == 0


async def test_generate_pipeline_retries_json_and_drops_invalid_fields(
    client: httpx.AsyncClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    project_id = await create_project(client, auth_headers)
    answer = {
        "name": "Exact-term finder",
        "description": "Hybrid search",
        "explanation": "Hybrid catches SKUs.",
        "spec": {
            "retrieval": "hybrid",
            "top_k": 999,
            "rerank": "bm25",
            "provider": "openai",
            "credential": "OPENAI_API_KEY",
            "unknown": 1,
        },
    }
    provider = FakeProvider(texts=["I think hybrid is best.", json.dumps(answer)])
    use_provider(monkeypatch, provider)
    response = await client.post(
        ai_url(project_id, "pipelines/generate"),
        json={"prompt": "find exact SKUs", "save": True},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["spec"]["retrieval"] == "hybrid"
    assert body["spec"]["rerank"] == "bm25"
    assert body["spec"]["top_k"] == 5
    assert body["spec"]["provider"] is None
    assert body["spec"]["credential"] is None
    assert "top_k" in body["explanation"]
    assert body["pipeline"]["name"] == "Exact-term finder"
    assert len(provider.requests) == 2

    use_provider(monkeypatch, FakeProvider(texts=["nope", "still nope"]))
    failed = await client.post(
        ai_url(project_id, "pipelines/generate"), json={"prompt": "x"}, headers=auth_headers
    )
    assert failed.status_code == 502
    assert failed.json()["error"]["code"] == "provider_error"


async def test_generate_code_compile_check(
    client: httpx.AsyncClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    project_id = await create_project(client, auth_headers)
    good = "Added a banner.\n```python\nprint('hello')\n```"
    use_provider(monkeypatch, FakeProvider(texts=[good]))
    ok = await client.post(
        ai_url(project_id, "code/generate"), json={"prompt": "banner"}, headers=auth_headers
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["code"] == "print('hello')\n"
    assert ok.json()["explanation"] == "Added a banner."

    use_provider(monkeypatch, FakeProvider(texts=["```python\ndef broken(:\n```"]))
    fallback = await client.post(
        ai_url(project_id, "code/generate"), json={"prompt": "x"}, headers=auth_headers
    )
    body = fallback.json()
    assert "did not compile" in body["explanation"]
    assert compiles(body["code"])
    assert "langgraph" in body["code"].lower()


def _tool_turn(*calls: ToolCall) -> ToolCallingResponse:
    return ToolCallingResponse(tool_calls=list(calls), model="fake-1")


async def test_copilot_tool_loop(
    client: httpx.AsyncClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    project_id = await create_project(client, auth_headers)
    draft = await client.post(
        f"{API}/projects/{project_id}/flows", json={"name": "Draft"}, headers=auth_headers
    )
    flow_id = draft.json()["id"]
    seen: dict[str, Any] = {}

    def final(request: ToolCallingRequest) -> ToolCallingResponse:
        results = request.messages[-1].tool_results
        seen["results"] = {result.name: result for result in results}
        return ToolCallingResponse(text="Prepared the secret card.", model="fake-1")

    provider = FakeProvider(
        tool_responses=[
            _tool_turn(ToolCall(id="c0", name="list_project_resources")),
            _tool_turn(
                ToolCall(
                    id="c1",
                    name="propose_secret",
                    arguments={"name": "STRIPE_API_KEY", "description": "Stripe key"},
                ),
                ToolCall(
                    id="c2",
                    name="propose_deployment",
                    arguments={"flow_id": flow_id, "name": "Prod"},
                ),
                ToolCall(id="c3", name="propose_secret", arguments={"name": "bad name"}),
                ToolCall(id="c4", name="navigate", arguments={"section": "secrets"}),
                ToolCall(id="c5", name="delete_everything", arguments={}),
            ),
            final,
        ]
    )
    use_provider(monkeypatch, provider)
    response = await client.post(
        ai_url(project_id, "copilot"),
        json={"messages": [{"role": "user", "content": "Store my Stripe key and deploy Draft"}]},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["reply"] == "Prepared the secret card."
    assert body["provider"] == "fake"
    kinds = [p["kind"] for p in body["proposals"]]
    assert kinds == ["create_secret", "navigate"]
    assert body["proposals"][0]["payload"] == {
        "name": "STRIPE_API_KEY",
        "description": "Stripe key",
    }
    assert body["proposals"][1]["payload"]["path"] == f"/projects/{project_id}/secrets"
    results = seen["results"]
    assert results["propose_deployment"].is_error
    assert "no saved version" in results["propose_deployment"].content
    assert results["propose_secret"].is_error  # the later invalid-name call
    assert results["delete_everything"].is_error
    # The resource listing went back to the model with the flow and no secret values.
    listing = json.loads(provider.tool_requests[1].messages[-1].tool_results[0].content)
    assert listing["flows"][0]["latest_version"] == 0
    assert listing["secret_names"] == []
    assert provider.tool_requests[0].messages[0].role is AgentRole.USER
    assert "never ask for" in provider.tool_requests[0].system


async def test_copilot_proposes_flow_and_deployment(
    client: httpx.AsyncClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    project_id = await create_project(client, auth_headers)
    kb = await create_kb(client, auth_headers, project_id)
    provider = FakeProvider(
        texts=[_rag_answer(kb["id"])],
        tool_responses=[
            _tool_turn(
                ToolCall(
                    id="c1",
                    name="propose_flow",
                    arguments={"description": "Q&A", "knowledge_base_ids": [kb["id"]]},
                )
            ),
            ToolCallingResponse(text="", model="fake-1"),
        ],
    )
    use_provider(monkeypatch, provider)
    response = await client.post(
        ai_url(project_id, "copilot"),
        json={"messages": [{"role": "user", "content": "Build a Q&A flow"}]},
        headers=auth_headers,
    )
    body = response.json()
    assert body["reply"]  # default reply when the model ends without text
    proposal = body["proposals"][0]
    assert proposal["kind"] == "create_flow"
    assert proposal["payload"]["name"] == "Handbook Q&A"
    assert len(proposal["payload"]["graph"]["nodes"]) == 6
    flows = await client.get(f"{API}/projects/{project_id}/flows", headers=auth_headers)
    assert flows.json()["items"] == []  # nothing created

    # A flow with a saved version can be proposed for deployment.
    provider.texts = [_rag_answer(kb["id"])]
    created = await client.post(
        ai_url(project_id, "flows/generate"),
        json={"prompt": "x", "knowledge_base_ids": [kb["id"]]},
        headers=auth_headers,
    )
    flow_id = created.json()["flow"]["id"]
    provider.tool_responses = [
        _tool_turn(
            ToolCall(
                id="d1", name="propose_deployment", arguments={"flow_id": flow_id, "name": "P"}
            )
        ),
        ToolCallingResponse(text="Ready to deploy.", model="fake-1"),
    ]
    deploy = await client.post(
        ai_url(project_id, "copilot"),
        json={"messages": [{"role": "user", "content": "deploy it"}]},
        headers=auth_headers,
    )
    proposals = deploy.json()["proposals"]
    assert proposals[0]["kind"] == "create_deployment"
    assert proposals[0]["payload"] == {"flow_id": flow_id, "name": "P"}


async def test_copilot_without_tool_support_uses_heuristics(
    client: httpx.AsyncClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    project_id = await create_project(client, auth_headers)
    use_provider(monkeypatch, FakeProvider(supports_tools=False))
    response = await client.post(
        ai_url(project_id, "copilot"),
        json={"messages": [{"role": "user", "content": "open settings"}]},
        headers=auth_headers,
    )
    body = response.json()
    assert body["local_demo"] is False
    assert body["proposals"][0]["payload"]["path"] == f"/projects/{project_id}/settings"
