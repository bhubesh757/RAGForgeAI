"""AI builder + Copilot in local demo mode (no model): deterministic heuristics via the API."""

import uuid
from typing import Any

import httpx
import pytest

from app.ai.code_generator import compiles
from tests.knowledge_bases.helpers import API, create_kb, create_project

pytestmark = pytest.mark.integration


def ai_url(project_id: str, path: str) -> str:
    return f"{API}/projects/{project_id}/ai/{path}"


async def _post(
    client: httpx.AsyncClient, headers: dict[str, str], project_id: str, path: str, body: Any
) -> httpx.Response:
    return await client.post(ai_url(project_id, path), json=body, headers=headers)


async def test_status_reports_local_demo(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    project_id = await create_project(client, auth_headers)
    response = await client.get(ai_url(project_id, "status"), headers=auth_headers)
    assert response.status_code == 200, response.text
    assert response.json() == {
        "provider": "local-extractive",
        "model": "extractive-v1",
        "local_demo": True,
    }


async def test_generate_flow_picks_template_and_creates_v1(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    project_id = await create_project(client, auth_headers)
    kb = await create_kb(client, auth_headers, project_id)
    response = await _post(
        client,
        auth_headers,
        project_id,
        "flows/generate",
        {"prompt": "An agent that uses tools to answer", "knowledge_base_ids": [kb["id"]]},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["local_demo"] is True
    assert body["provider"] == "local-extractive"
    assert body["name"] == "Agentic RAG (tool-using agent)"
    assert not [i for i in body["issues"] if i["severity"] == "error"]
    agent = next(n for n in body["graph"]["nodes"] if n["type"] == "orchestration.agent")
    assert agent["config"]["knowledge_base_ids"] == [kb["id"]]
    assert body["flow"]["latest_version"] == 1
    assert body["flow"]["graph"] == body["graph"]

    triage = await _post(
        client,
        auth_headers,
        project_id,
        "flows/generate",
        {"prompt": "Triage support tickets", "create": False, "name": "Mine"},
    )
    assert triage.status_code == 200
    assert triage.json()["flow"] is None
    assert triage.json()["name"] == "Mine"
    assert any(n["type"] == "orchestration.router" for n in triage.json()["graph"]["nodes"])
    # Without a chosen KB the first project KB is used for the default RAG Q&A template.
    plain = await _post(
        client, auth_headers, project_id, "flows/generate", {"prompt": "Answer questions"}
    )
    kb_node = next(n for n in plain.json()["graph"]["nodes"] if n["type"] == "rag.knowledge_base")
    assert kb_node["config"]["knowledge_base_id"] == kb["id"]
    listed = await client.get(f"{API}/projects/{project_id}/flows", headers=auth_headers)
    assert len(listed.json()["items"]) == 2

    foreign = await _post(
        client,
        auth_headers,
        project_id,
        "flows/generate",
        {"prompt": "x", "knowledge_base_ids": [str(uuid.uuid4())]},
    )
    assert foreign.status_code == 404


async def test_generate_flow_without_kb_stays_draft(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    project_id = await create_project(client, auth_headers)
    response = await _post(
        client, auth_headers, project_id, "flows/generate", {"prompt": "Simple RAG"}
    )
    assert response.status_code == 200
    body = response.json()
    assert any(i["severity"] == "error" for i in body["issues"])
    assert body["flow"]["latest_version"] == 0


async def test_generate_pipeline_keywords_and_save_with_unique_names(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    project_id = await create_project(client, auth_headers)
    kb = await create_kb(client, auth_headers, project_id)
    prompt = "Hybrid search, BM25, diverse results with MMR, grading and a groundedness check"
    body = {"prompt": prompt, "knowledge_base_id": kb["id"], "save": True}
    first = await _post(client, auth_headers, project_id, "pipelines/generate", body)
    assert first.status_code == 200, first.text
    result = first.json()
    spec = result["spec"]
    assert spec["retrieval"] == "hybrid"
    assert spec["rerank"] == "bm25"
    assert spec["mmr"] is True
    assert spec["grade_documents"] is True
    assert spec["self_check"] is True
    assert spec["provider"] is None
    assert result["local_demo"] is True
    assert result["pipeline"]["knowledge_base_id"] == kb["id"]
    second = await _post(client, auth_headers, project_id, "pipelines/generate", body)
    assert second.status_code == 200, second.text
    assert second.json()["pipeline"]["name"] == f"{result['pipeline']['name']} (2)"
    assert second.json()["name"] == second.json()["pipeline"]["name"]

    hyde = await _post(
        client, auth_headers, project_id, "pipelines/generate", {"prompt": "Use HyDE"}
    )
    assert hyde.json()["spec"]["query_strategy"] == "hyde"
    assert hyde.json()["pipeline"] is None


async def test_generate_code_returns_template(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    project_id = await create_project(client, auth_headers)
    response = await _post(
        client,
        auth_headers,
        project_id,
        "code/generate",
        {"prompt": "Add logging", "spec": {"query_strategy": "hyde"}},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["language"] == "python"
    assert body["local_demo"] is True
    assert "Local demo" in body["explanation"]
    assert compiles(body["code"])
    assert "hyde" in body["code"].lower()


async def test_copilot_heuristics(client: httpx.AsyncClient, auth_headers: dict[str, str]) -> None:
    project_id = await create_project(client, auth_headers)

    async def ask(text: str) -> dict[str, Any]:
        response = await _post(
            client,
            auth_headers,
            project_id,
            "copilot",
            {
                "messages": [
                    {"role": "assistant", "content": "Hi!"},
                    {"role": "user", "content": text},
                ]
            },
        )
        assert response.status_code == 200, response.text
        result: dict[str, Any] = response.json()
        assert result["local_demo"] is True
        return result

    secret = await ask("Please add a secret for my OpenAI API key")
    assert [p["kind"] for p in secret["proposals"]] == ["create_secret"]
    proposal = secret["proposals"][0]
    assert proposal["payload"]["name"] == "OPENAI_API_KEY"
    assert set(proposal["payload"]) == {"name", "description"}
    uuid.UUID(proposal["id"])

    deploy = await ask("deploy my flow")
    assert [p["kind"] for p in deploy["proposals"]] == ["navigate"]
    assert deploy["proposals"][0]["payload"]["path"] == f"/projects/{project_id}/flows"

    nav = await ask("Go to the knowledge bases")
    assert nav["proposals"][0]["payload"] == {
        "path": f"/projects/{project_id}/knowledge-bases",
        "label": "Knowledge bases",
    }

    kb = await ask('Create a knowledge base called "Handbook"')
    assert kb["proposals"][0]["kind"] == "create_knowledge_base"
    assert kb["proposals"][0]["payload"]["name"] == "Handbook"

    pipeline = await ask("Build a hybrid pipeline with rerank")
    assert pipeline["proposals"][0]["kind"] == "create_pipeline"
    assert pipeline["proposals"][0]["payload"]["spec"]["retrieval"] == "hybrid"

    flow = await ask("Make a RAG chatbot flow")
    assert flow["proposals"][0]["kind"] == "create_flow"
    assert flow["proposals"][0]["payload"]["graph"]["nodes"]

    other = await ask("hello there")
    assert other["proposals"] == []
    # Nothing was created server-side.
    flows = await client.get(f"{API}/projects/{project_id}/flows", headers=auth_headers)
    assert flows.json()["items"] == []


async def test_access_control_and_limits(
    client: httpx.AsyncClient, auth_headers: dict[str, str], register_user: Any
) -> None:
    project_id = await create_project(client, auth_headers)
    other = await register_user(email="mallory@example.com")
    assert (await client.get(ai_url(project_id, "status"), headers=other)).status_code == 404
    for path, body in (
        ("flows/generate", {"prompt": "x"}),
        ("pipelines/generate", {"prompt": "x"}),
        ("code/generate", {"prompt": "x"}),
        ("copilot", {"messages": [{"role": "user", "content": "x"}]}),
    ):
        response = await _post(client, other, project_id, path, body)
        assert response.status_code == 404, (path, response.text)
    assert (await client.get(ai_url(project_id, "status"))).status_code == 401
    too_many = {"messages": [{"role": "user", "content": "x"}] * 21}
    assert (await _post(client, auth_headers, project_id, "copilot", too_many)).status_code == 422
    too_long = {"messages": [{"role": "user", "content": "x" * 4001}]}
    assert (await _post(client, auth_headers, project_id, "copilot", too_long)).status_code == 422
    bad_role = {"messages": [{"role": "system", "content": "x"}]}
    assert (await _post(client, auth_headers, project_id, "copilot", bad_role)).status_code == 422
