"""Code pipelines through the HTTP API against real PostgreSQL + pgvector."""

import json
import uuid
from typing import Any

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.db.models import KnowledgeBase
from app.pipelines import store
from app.pipelines.service import build_deps
from tests.api.helpers import API, create_project
from tests.api_keys.helpers import bearer, create_api_key, create_deployment
from tests.conftest import DrainJobs, RegisterUser
from tests.knowledge_bases.helpers import create_kb, upload_ok

pytestmark = pytest.mark.integration

POLICIES = (
    "Refund policy: customers can request a refund within 30 days of purchase.\n\n"
    "Shipping policy: orders ship within two business days to most regions.\n\n"
    "Warranty: hardware is covered for one year against manufacturing defects."
)
CATALOG = (
    "Catalog entry: pump model KV-4471 ships with a ceramic seal and a two year guarantee.\n\n"
    "Catalog entry: pump model KV-9902 ships with a steel seal and a one year guarantee."
)


async def make_kb(
    client: httpx.AsyncClient, headers: dict[str, str], drain_jobs: DrainJobs
) -> tuple[str, str]:
    pid = await create_project(client, headers)
    kb = await create_kb(client, headers, pid, chunk_size=120, chunk_overlap=20)
    await upload_ok(client, headers, pid, kb["id"], "policies.txt", POLICIES.encode())
    await upload_ok(client, headers, pid, kb["id"], "catalog.txt", CATALOG.encode())
    await drain_jobs()
    return pid, kb["id"]


async def test_presets_and_compile(client: httpx.AsyncClient, auth_headers: dict[str, str]) -> None:
    presets = (await client.get(f"{API}/pipeline-presets", headers=auth_headers)).json()["items"]
    assert [p["id"] for p in presets][:2] == ["naive-similarity", "hybrid-rrf"]
    assert {"spec", "techniques", "description"} <= set(presets[0])

    spec = next(p for p in presets if p["id"] == "corrective-rag")["spec"]
    response = await client.post(
        f"{API}/pipelines/compile", json={"spec": spec, "title": "T"}, headers=auth_headers
    )
    assert response.status_code == 200, response.text
    body = response.json()
    compile(body["code"], "pipeline.py", "exec")
    node_ids = {n["id"] for n in body["topology"]["nodes"]}
    assert "rewrite_query" in node_ids
    labels = {e["label"] for e in body["topology"]["edges"] if e["conditional"]}
    assert labels == {"continue", "rewrite"}
    assert set(body["topology"]["layout"]) == node_ids

    bad = await client.post(
        f"{API}/pipelines/compile", json={"spec": {"top_k": 0}}, headers=auth_headers
    )
    assert bad.status_code == 422
    unknown = await client.post(
        f"{API}/pipelines/compile", json={"spec": {"nope": 1}}, headers=auth_headers
    )
    assert unknown.status_code == 422


async def test_requires_authentication(client: httpx.AsyncClient) -> None:
    assert (await client.get(f"{API}/pipeline-presets")).status_code == 401
    assert (await client.post(f"{API}/pipelines/compile", json={})).status_code == 401


async def test_crud_conflict_and_foreign_kb(
    client: httpx.AsyncClient, register_user: RegisterUser
) -> None:
    alice = await register_user(email="alice-pl@example.com")
    bob = await register_user(email="bob-pl@example.com")
    pid = await create_project(client, alice)
    other_pid = await create_project(client, alice, name="Other")
    kb = await create_kb(client, alice, pid)
    foreign_kb = await create_kb(client, alice, other_pid)
    base = f"{API}/projects/{pid}/pipelines"

    created = await client.post(
        base,
        json={
            "name": "Mine",
            "description": "d",
            "spec": {"retrieval": "hybrid", "top_k": 3},
            "knowledge_base_id": kb["id"],
        },
        headers=alice,
    )
    assert created.status_code == 201, created.text
    pipeline = created.json()
    assert pipeline["spec"]["retrieval"] == "hybrid"
    assert pipeline["spec"]["top_k"] == 3
    assert pipeline["knowledge_base_id"] == kb["id"]

    duplicate = await client.post(base, json={"name": "Mine"}, headers=alice)
    assert duplicate.status_code == 409
    foreign = await client.post(
        base, json={"name": "X", "knowledge_base_id": foreign_kb["id"]}, headers=alice
    )
    assert foreign.status_code == 404
    invalid_spec = await client.post(
        base, json={"name": "Y", "spec": {"top_k": 999}}, headers=alice
    )
    assert invalid_spec.status_code == 422

    listing = (await client.get(base, headers=alice)).json()["items"]
    assert [p["id"] for p in listing] == [pipeline["id"]]
    one = f"{base}/{pipeline['id']}"
    assert (await client.get(one, headers=alice)).json()["name"] == "Mine"

    other = await client.post(base, json={"name": "Second"}, headers=alice)
    clash = await client.patch(f"{base}/{other.json()['id']}", json={"name": "Mine"}, headers=alice)
    assert clash.status_code == 409
    patched = await client.patch(
        one,
        json={"description": "new", "spec": {"mmr": True}, "knowledge_base_id": None},
        headers=alice,
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["description"] == "new"
    assert patched.json()["spec"]["mmr"] is True
    assert patched.json()["knowledge_base_id"] is None
    bad_kb = await client.patch(one, json={"knowledge_base_id": foreign_kb["id"]}, headers=alice)
    assert bad_kb.status_code == 404

    # Bob cannot see or touch Alice's project.
    assert (await client.get(base, headers=bob)).status_code == 404
    assert (await client.get(one, headers=bob)).status_code == 404
    assert (await client.patch(one, json={"name": "Z"}, headers=bob)).status_code == 404
    assert (await client.delete(one, headers=bob)).status_code == 404

    assert (await client.delete(one, headers=alice)).status_code == 204
    assert (await client.get(one, headers=alice)).status_code == 404
    # A pipeline of another project is not reachable through this project's URL.
    assert (
        await client.get(
            f"{API}/projects/{other_pid}/pipelines/{other.json()['id']}", headers=alice
        )
    ).status_code == 404


@pytest.mark.parametrize(
    "preset_id", ["naive-similarity", "hybrid-rrf", "advanced-self-rag", "corrective-rag"]
)
async def test_run_presets_returns_answer_citations_and_trace(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    drain_jobs: DrainJobs,
    preset_id: str,
) -> None:
    pid, kb_id = await make_kb(client, auth_headers, drain_jobs)
    presets = (await client.get(f"{API}/pipeline-presets", headers=auth_headers)).json()["items"]
    spec = next(p for p in presets if p["id"] == preset_id)["spec"]
    response = await client.post(
        f"{API}/projects/{pid}/pipeline-runs",
        json={"question": "How do I get a refund?", "knowledge_base_id": kb_id, "spec": spec},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["answer"]
    assert result["citations"], result
    assert result["documents"]
    assert result["provider"]
    assert "refund" in " ".join(d["excerpt"].lower() for d in result["documents"])
    finished = [e["node"] for e in result["trace"] if e["type"] == "node_finished"]
    assert finished[0] == "analyze_query"
    assert "generate" in finished
    assert all("duration_ms" in e for e in result["trace"] if e["type"] == "node_finished")
    if preset_id == "advanced-self-rag":
        assert result["groundedness"] is not None
        assert "self_check" in finished


async def test_run_with_saved_pipeline_and_validation_errors(
    client: httpx.AsyncClient, auth_headers: dict[str, str], drain_jobs: DrainJobs
) -> None:
    pid, kb_id = await make_kb(client, auth_headers, drain_jobs)
    saved = await client.post(
        f"{API}/projects/{pid}/pipelines",
        json={"name": "Saved", "knowledge_base_id": kb_id, "spec": {"retrieval": "hybrid"}},
        headers=auth_headers,
    )
    url = f"{API}/projects/{pid}/pipeline-runs"
    ok = await client.post(
        url, json={"question": "refund", "pipeline_id": saved.json()["id"]}, headers=auth_headers
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["trace"]

    no_kb = await client.post(url, json={"question": "refund"}, headers=auth_headers)
    assert no_kb.status_code == 422
    missing_pipeline = await client.post(
        url, json={"question": "q", "pipeline_id": str(uuid.uuid4())}, headers=auth_headers
    )
    assert missing_pipeline.status_code == 404
    missing_kb = await client.post(
        url, json={"question": "q", "knowledge_base_id": str(uuid.uuid4())}, headers=auth_headers
    )
    assert missing_kb.status_code == 404
    empty = await client.post(
        url, json={"question": "", "knowledge_base_id": kb_id}, headers=auth_headers
    )
    assert empty.status_code == 422


async def test_keyword_search_finds_exact_sku(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    drain_jobs: DrainJobs,
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
) -> None:
    pid, kb_id = await make_kb(client, auth_headers, drain_jobs)
    async with session_factory() as session:
        kb = await session.get(KnowledgeBase, uuid.UUID(kb_id))
        assert kb is not None
        async with session_factory() as search_session:
            hits = await store.keyword_search(
                search_session,
                project_id=uuid.UUID(pid),
                knowledge_base_id=kb.id,
                query="KV-4471",
                limit=5,
            )
        assert hits
        assert "KV-4471" in hits[0].content
        assert hits[0].document_name == "catalog.txt"
        assert hits[0].sources == ("keyword",)
        assert hits[0].embedding is not None
        none = await store.keyword_search(
            session, project_id=uuid.UUID(pid), knowledge_base_id=kb.id, query="zzzzqq", limit=5
        )
        assert none == []
        assert (
            await store.keyword_search(
                session, project_id=uuid.UUID(pid), knowledge_base_id=kb.id, query="  -- ", limit=5
            )
            == []
        )
        # Tenant scoping: another project id sees nothing.
        scoped = await store.keyword_search(
            session, project_id=uuid.uuid4(), knowledge_base_id=kb.id, query="KV-4471", limit=5
        )
        assert scoped == []
        deps, _ = await build_deps(
            session_factory,
            settings,
            kb,
            spec=__import__("app.pipelines.spec", fromlist=["PipelineSpec"]).PipelineSpec(),
        )
        vector = await deps.vector_search(await deps.embed("refund"), 3, "vector")
        assert vector
        assert vector[0].sources == ("vector",)
        assert [c.score for c in vector] == sorted((c.score for c in vector), reverse=True)

    # End to end: the hybrid pipeline surfaces the exact-term chunk.
    response = await client.post(
        f"{API}/projects/{pid}/pipeline-runs",
        json={
            "question": "KV-4471",
            "knowledge_base_id": kb_id,
            "spec": {"retrieval": "keyword", "top_k": 2},
        },
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    docs = response.json()["documents"]
    assert docs
    assert "KV-4471" in docs[0]["excerpt"]
    assert docs[0]["found_by"] == ["keyword"]
    hybrid = await client.post(
        f"{API}/projects/{pid}/pipeline-runs",
        json={"question": "KV-4471", "knowledge_base_id": kb_id, "spec": {"retrieval": "hybrid"}},
        headers=auth_headers,
    )
    assert any("KV-4471" in d["excerpt"] for d in hybrid.json()["documents"])


def parse_sse(text: str) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    for block in text.replace("\r\n", "\n").split("\n\n"):
        name, data = None, None
        for line in block.split("\n"):
            if line.startswith("event:"):
                name = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data = line.split(":", 1)[1].strip()
        if name and data:
            events.append((name, json.loads(data)))
    return events


async def test_stream_yields_node_events_then_result(
    client: httpx.AsyncClient, auth_headers: dict[str, str], drain_jobs: DrainJobs
) -> None:
    pid, kb_id = await make_kb(client, auth_headers, drain_jobs)
    response = await client.post(
        f"{API}/projects/{pid}/pipeline-runs/stream",
        json={
            "question": "How do I get a refund?",
            "knowledge_base_id": kb_id,
            "spec": {"retrieval": "hybrid", "grade_documents": True},
        },
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")
    events = parse_sse(response.text)
    names = [name for name, _ in events]
    assert names[-1] == "result"
    assert set(names[:-1]) <= {"node_started", "node_finished", "node_failed"}
    assert names.count("node_started") == names.count("node_finished") >= 6
    assert events[0][1] == {"type": "node_started", "node": "analyze_query"}
    result = events[-1][1]
    assert result["answer"]
    assert result["citations"]
    assert [e["node"] for e in result["trace"] if e["type"] == "node_finished"] == [
        d["node"] for n, d in events if n == "node_finished"
    ]


async def test_stream_and_run_access_control(
    client: httpx.AsyncClient,
    register_user: RegisterUser,
    drain_jobs: DrainJobs,
) -> None:
    alice = await register_user(email="alice-run@example.com")
    bob = await register_user(email="bob-run@example.com")
    pid, kb_id = await make_kb(client, alice, drain_jobs)
    body = {"question": "refund", "knowledge_base_id": kb_id}
    assert (
        await client.post(f"{API}/projects/{pid}/pipeline-runs", json=body, headers=bob)
    ).status_code == 404
    assert (
        await client.post(f"{API}/projects/{pid}/pipeline-runs/stream", json=body, headers=bob)
    ).status_code == 404
    # Bob's own project cannot reference Alice's knowledge base.
    bob_pid = await create_project(client, bob)
    assert (
        await client.post(f"{API}/projects/{bob_pid}/pipeline-runs", json=body, headers=bob)
    ).status_code == 404
    assert (await client.post(f"{API}/projects/{pid}/pipeline-runs", json=body)).status_code == 401


# ------------------------------------------------------------------------------ deploy bridge
async def test_create_flow_validates_deploys_and_invokes(
    client: httpx.AsyncClient, auth_headers: dict[str, str], drain_jobs: DrainJobs
) -> None:
    pid, kb_id = await make_kb(client, auth_headers, drain_jobs)
    pipeline = (
        await client.post(
            f"{API}/projects/{pid}/pipelines",
            json={
                "name": "Hybrid",
                "knowledge_base_id": kb_id,
                "spec": {"retrieval": "hybrid", "rerank": "bm25"},
            },
            headers=auth_headers,
        )
    ).json()
    created = await client.post(
        f"{API}/projects/{pid}/pipelines/{pipeline['id']}/flow",
        json={"name": "Hybrid flow"},
        headers=auth_headers,
    )
    assert created.status_code == 201, created.text
    flow = created.json()
    assert flow["name"] == "Hybrid flow"
    assert flow["latest_version"] == 1
    assert [n["type"] for n in flow["graph"]["nodes"]] == [
        "core.input",
        "rag.knowledge_base",
        "rag.code_pipeline",
        "core.output",
    ]
    by_type = {n["type"]: n for n in flow["graph"]["nodes"]}
    assert by_type["rag.knowledge_base"]["config"]["knowledge_base_id"] == kb_id
    assert by_type["rag.code_pipeline"]["config"] == {"pipeline_id": pipeline["id"]}
    xs = [n["position"]["x"] for n in flow["graph"]["nodes"]]
    assert xs[0] < xs[2] < xs[3]

    # Default name and no body at all are accepted.
    default = await client.post(
        f"{API}/projects/{pid}/pipelines/{pipeline['id']}/flow", headers=auth_headers
    )
    assert default.status_code == 201, default.text
    assert default.json()["name"] == "Hybrid (flow)"

    validation = await client.post(
        f"{API}/projects/{pid}/flows/{flow['id']}/validate", json={}, headers=auth_headers
    )
    assert validation.status_code == 200, validation.text
    assert not [i for i in validation.json()["issues"] if i["severity"] == "error"]

    _, token = await create_api_key(client, auth_headers, pid)
    await create_deployment(client, auth_headers, pid, flow["id"], slug="pipeline-bot")
    invoked = await client.post(
        f"{API}/public/deployments/pipeline-bot/invoke",
        json={"inputs": {"question": "How do I get a refund?"}},
        headers=bearer(token),
    )
    assert invoked.status_code == 200, invoked.text
    body = invoked.json()
    assert body["status"] == "succeeded", body
    answer = body["outputs"]["answer"]
    assert answer["text"]
    assert answer["metadata"]["pipeline"] == "Hybrid"
    assert "generate" in answer["metadata"]["stages"]
    assert answer["citations"]

    run = (
        await client.get(f"{API}/projects/{pid}/runs/{body['run_id']}", headers=auth_headers)
    ).json()
    node_run = next(n for n in run["node_runs"] if n["node_id"] == "pipeline")
    assert node_run["status"] == "succeeded"
    messages = " ".join(str(log.get("message", "")) for log in node_run.get("logs", []))
    assert "fuse_rrf" in messages or "generate" in messages


async def test_create_flow_errors(client: httpx.AsyncClient, register_user: RegisterUser) -> None:
    alice = await register_user(email="alice-fl@example.com")
    bob = await register_user(email="bob-fl@example.com")
    pid = await create_project(client, alice)
    pipeline = (
        await client.post(f"{API}/projects/{pid}/pipelines", json={"name": "NoKB"}, headers=alice)
    ).json()
    url = f"{API}/projects/{pid}/pipelines/{pipeline['id']}/flow"
    assert (await client.post(url, json={}, headers=alice)).status_code == 422
    assert (await client.post(url, json={}, headers=bob)).status_code == 404
    missing = f"{API}/projects/{pid}/pipelines/{uuid.uuid4()}/flow"
    assert (await client.post(missing, json={}, headers=alice)).status_code == 404


async def test_node_validation_reports_missing_pipeline(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    pid = await create_project(client, auth_headers)
    graph = {
        "nodes": [
            {"id": "q", "type": "core.input", "config": {"name": "question"}},
            {
                "id": "p",
                "type": "rag.code_pipeline",
                "config": {"pipeline_id": str(uuid.uuid4())},
            },
            {"id": "o", "type": "core.output", "config": {"name": "answer"}},
        ],
        "edges": [
            {
                "id": "e1",
                "source": "q",
                "source_port": "text",
                "target": "p",
                "target_port": "query",
            },
            {
                "id": "e2",
                "source": "p",
                "source_port": "answer",
                "target": "o",
                "target_port": "value",
            },
        ],
    }
    flow = await client.post(
        f"{API}/projects/{pid}/flows", json={"name": "F", "graph": graph}, headers=auth_headers
    )
    assert flow.status_code == 201, flow.text
    response = await client.post(
        f"{API}/projects/{pid}/flows/{flow.json()['id']}/validate", json={}, headers=auth_headers
    )
    assert response.status_code == 200, response.text
    codes = {i["code"] for i in response.json()["issues"]}
    assert "pipeline_not_found" in codes
    types = (await client.get(f"{API}/node-types", headers=auth_headers)).json()
    flat = types if isinstance(types, list) else types.get("items", types)
    assert any(t["type"] == "rag.code_pipeline" for t in flat)
