"""Evaluation runs executed by the worker job against real PostgreSQL + pgvector.

Offline providers: local-hash embeddings and the local-extractive LLM (conftest).
"""

import asyncio
import json
import uuid
from typing import Any

import httpx
import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import EvalRun, Run, RunSource
from app.evaluations import runner
from app.pipelines.graph import run_pipeline as real_run_pipeline
from app.playground.graph import build_playground_graph
from app.playground.schemas import PlaygroundConfig
from app.providers.llm.base import LLMProvider, LLMRequest, LLMResponse
from tests.api.helpers import API
from tests.conftest import DrainJobs
from tests.evaluations.helpers import (
    create_dataset,
    get_results,
    get_run,
    make_kb,
    runs_url,
    start_run,
)

pytestmark = pytest.mark.integration

CASES: list[dict[str, Any]] = [
    {
        "question": "How many days do customers have to request a refund?",
        "expected_answer": "30 days",
        "expected_sources": ["Policies.TXT"],
    },
    {
        "question": "Which pump ships with a ceramic seal?",
        "expected_sources": ["catalog.txt"],
    },
    {"question": "What is the warranty period for hardware?"},
]


def pipeline_target(kb_id: str) -> dict[str, Any]:
    return {"kind": "pipeline", "spec": {"retrieval": "hybrid"}, "knowledge_base_id": kb_id}


async def save_flow(
    client: httpx.AsyncClient, headers: dict[str, str], pid: str, kb_id: str
) -> dict[str, Any]:
    """A saved (versioned) Input -> KB -> Retriever -> Prompt -> LLM -> Output flow."""
    graph = build_playground_graph(uuid.UUID(kb_id), PlaygroundConfig()).model_dump(mode="json")
    flow = await client.post(
        f"{API}/projects/{pid}/flows", json={"name": "Support RAG", "graph": graph}, headers=headers
    )
    assert flow.status_code == 201, flow.text
    version = await client.post(
        f"{API}/projects/{pid}/flows/{flow.json()['id']}/versions", headers=headers
    )
    assert version.status_code == 201, version.text
    result: dict[str, Any] = flow.json()
    return result


async def test_pipeline_target_end_to_end(
    client: httpx.AsyncClient, auth_headers: dict[str, str], drain_jobs: DrainJobs
) -> None:
    pid, kb_id = await make_kb(client, auth_headers, drain_jobs)
    dataset = await create_dataset(client, auth_headers, pid, cases=CASES)
    run = await start_run(
        client, auth_headers, pid, {"dataset_id": dataset["id"], "target": pipeline_target(kb_id)}
    )
    await drain_jobs()

    finished = await get_run(client, auth_headers, pid, run["id"])
    assert finished["status"] == "succeeded", finished
    assert finished["total"] == finished["completed"] == 3
    assert finished["failed"] == 0
    assert finished["started_at"]
    assert finished["finished_at"]
    assert finished["error"] is None

    results = await get_results(client, auth_headers, pid, run["id"])
    assert [r["question"] for r in results] == [c["question"] for c in CASES]
    assert [r["position"] for r in results] == [0, 1, 2]
    refund, pump, warranty = results
    for result in results:
        assert result["status"] == "succeeded"
        assert result["answer"]
        assert result["retrieved"]
        assert set(result["retrieved"][0]) == {"filename", "chunk_index", "score"}
        assert result["run_id"] is None  # pipeline targets create no Run row
        assert result["duration_ms"] is not None
        assert result["error"] is None
        assert "groundedness" in result["metrics"]

    # Retrieval metrics only where expected sources exist; answer metrics only with an answer.
    assert {"hit_rate@k", "precision@k", "recall@k", "mrr"} <= set(refund["metrics"])
    assert {"exact_match", "contains_answer", "token_f1"} <= set(refund["metrics"])
    assert refund["metrics"]["hit_rate@k"] == {"value": 1.0, "error": None}
    assert refund["metrics"]["recall@k"]["value"] == 1.0
    assert "hit_rate@k" in pump["metrics"]
    assert "exact_match" not in pump["metrics"]
    assert set(warranty["metrics"]) == {"groundedness"}
    assert all(item["error"] is None for r in results for item in r["metrics"].values())

    summary = finished["summary"]
    assert summary["cases_succeeded"] == 3
    assert summary["cases_failed"] == 0
    assert summary["metrics"]["hit_rate@k"]["count"] == 2
    assert summary["metrics"]["groundedness"]["count"] == 3
    assert summary["metrics"]["exact_match"]["count"] == 1
    assert summary["latency_p50_ms"] is not None
    assert summary["latency_p95_ms"] >= summary["latency_p50_ms"]

    # A saved pipeline target resolves its knowledge base and label.
    saved = await client.post(
        f"{API}/projects/{pid}/pipelines",
        json={"name": "Hybrid", "knowledge_base_id": kb_id, "spec": {"retrieval": "hybrid"}},
        headers=auth_headers,
    )
    second = await start_run(
        client,
        auth_headers,
        pid,
        {
            "dataset_id": dataset["id"],
            "target": {"kind": "pipeline", "pipeline_id": saved.json()["id"]},
            "config": {"top_k": 1},
        },
    )
    assert second["target_label"] == "Hybrid · kb"
    assert second["target"]["knowledge_base_id"] == kb_id
    await drain_jobs()
    assert (await get_run(client, auth_headers, pid, second["id"]))["status"] == "succeeded"
    listing = (await client.get(runs_url(pid), headers=auth_headers)).json()["items"]
    assert [r["id"] for r in listing] == [second["id"], run["id"]]


async def test_flow_target_creates_evaluation_runs(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    drain_jobs: DrainJobs,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    pid, kb_id = await make_kb(client, auth_headers, drain_jobs)
    flow = await save_flow(client, auth_headers, pid, kb_id)
    dataset = await create_dataset(client, auth_headers, pid, cases=CASES[:2])
    run = await start_run(
        client,
        auth_headers,
        pid,
        {"dataset_id": dataset["id"], "target": {"kind": "flow", "flow_id": flow["id"]}},
    )
    assert run["target"] == {"kind": "flow", "flow_id": flow["id"], "version": 1}
    assert run["target_label"] == "Support RAG v1"
    await drain_jobs()

    finished = await get_run(client, auth_headers, pid, run["id"])
    assert finished["status"] == "succeeded", finished
    assert finished["completed"] == 2
    results = await get_results(client, auth_headers, pid, run["id"])
    for result in results:
        assert result["status"] == "succeeded", result
        assert result["answer"]
        assert result["retrieved"], result
        assert result["run_id"]
        assert "groundedness" in result["metrics"]
        assert "mrr" in result["metrics"]
    assert results[0]["metrics"]["hit_rate@k"]["value"] == 1.0
    assert "token_f1" in results[0]["metrics"]

    async with session_factory() as session:
        runs = list(
            await session.scalars(
                select(Run).where(Run.id.in_([uuid.UUID(r["run_id"]) for r in results]))
            )
        )
    assert len(runs) == 2
    assert all(r.source == RunSource.EVALUATION for r in runs)
    assert all(r.status == "succeeded" for r in runs)
    assert all(r.flow_id == uuid.UUID(flow["id"]) and r.flow_version == 1 for r in runs)
    # The case runs are visible through the normal runs API.
    detail = await client.get(
        f"{API}/projects/{pid}/runs/{results[0]['run_id']}", headers=auth_headers
    )
    assert detail.status_code == 200


async def test_case_failure_does_not_fail_the_run_and_rerun_failed(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    drain_jobs: DrainJobs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pid, kb_id = await make_kb(client, auth_headers, drain_jobs)
    dataset = await create_dataset(client, auth_headers, pid, cases=CASES)

    async def flaky(spec: Any, deps: Any, question: str) -> Any:
        if "pump" in question:
            raise RuntimeError("boom")
        return await real_run_pipeline(spec, deps, question)

    monkeypatch.setattr(runner, "run_pipeline", flaky)
    run = await start_run(
        client, auth_headers, pid, {"dataset_id": dataset["id"], "target": pipeline_target(kb_id)}
    )
    await drain_jobs()
    finished = await get_run(client, auth_headers, pid, run["id"])
    assert finished["status"] == "succeeded"
    assert finished["completed"] == 3
    assert finished["failed"] == 1
    assert finished["summary"]["cases_failed"] == 1
    results = await get_results(client, auth_headers, pid, run["id"])
    failed = results[1]
    assert failed["status"] == "failed"
    assert failed["answer"] is None
    assert failed["metrics"] == {}  # no data -> no metrics, never zeros
    assert failed["error"] == {"code": "case_error", "message": "The case failed unexpectedly"}

    monkeypatch.setattr(runner, "run_pipeline", real_run_pipeline)
    response = await client.post(f"{runs_url(pid)}/{run['id']}/rerun-failed", headers=auth_headers)
    assert response.status_code == 202, response.text
    rerun = response.json()
    assert rerun["rerun_of"] == run["id"]
    assert rerun["total"] == 1
    assert rerun["target"] == finished["target"]
    await drain_jobs()
    rerun_results = await get_results(client, auth_headers, pid, rerun["id"])
    assert [r["question"] for r in rerun_results] == [CASES[1]["question"]]
    assert rerun_results[0]["status"] == "succeeded"
    assert rerun_results[0]["case_id"] == failed["case_id"]
    assert (await get_run(client, auth_headers, pid, rerun["id"]))["status"] == "succeeded"


async def test_all_cases_failing_fails_the_run(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    drain_jobs: DrainJobs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pid, kb_id = await make_kb(client, auth_headers, drain_jobs)
    dataset = await create_dataset(client, auth_headers, pid, cases=CASES[:2])

    async def broken(spec: Any, deps: Any, question: str) -> Any:
        raise TimeoutError

    monkeypatch.setattr(runner, "run_pipeline", broken)
    run = await start_run(
        client, auth_headers, pid, {"dataset_id": dataset["id"], "target": pipeline_target(kb_id)}
    )
    await drain_jobs()
    finished = await get_run(client, auth_headers, pid, run["id"])
    assert finished["status"] == "failed"
    assert finished["error"]["code"] == "all_cases_failed"
    assert finished["failed"] == 2
    results = await get_results(client, auth_headers, pid, run["id"])
    assert all(r["error"]["code"] == "timeout" for r in results)


async def test_deleted_knowledge_base_fails_the_run(
    client: httpx.AsyncClient, auth_headers: dict[str, str], drain_jobs: DrainJobs
) -> None:
    pid, kb_id = await make_kb(client, auth_headers, drain_jobs)
    dataset = await create_dataset(client, auth_headers, pid, cases=CASES[:1])
    run = await start_run(
        client, auth_headers, pid, {"dataset_id": dataset["id"], "target": pipeline_target(kb_id)}
    )
    deleted = await client.delete(
        f"{API}/projects/{pid}/knowledge-bases/{kb_id}", headers=auth_headers
    )
    assert deleted.status_code == 204
    await drain_jobs()
    finished = await get_run(client, auth_headers, pid, run["id"])
    assert finished["status"] == "failed"
    assert "knowledge base" in finished["error"]["message"]


async def test_cancel_while_running_stops_after_the_current_case(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    drain_jobs: DrainJobs,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pid, kb_id = await make_kb(client, auth_headers, drain_jobs)
    dataset = await create_dataset(client, auth_headers, pid, cases=CASES)
    run = await start_run(
        client, auth_headers, pid, {"dataset_id": dataset["id"], "target": pipeline_target(kb_id)}
    )

    async def cancel_during_first(spec: Any, deps: Any, question: str) -> Any:
        state = await real_run_pipeline(spec, deps, question)
        response = await client.post(f"{runs_url(pid)}/{run['id']}/cancel", headers=auth_headers)
        assert response.status_code == 200
        assert response.json()["status"] == "running"  # cooperative: still running
        return state

    monkeypatch.setattr(runner, "run_pipeline", cancel_during_first)
    await drain_jobs()
    finished = await get_run(client, auth_headers, pid, run["id"])
    assert finished["status"] == "cancelled"
    assert finished["error"]["code"] == "cancelled"
    assert finished["total"] == 3
    assert finished["completed"] == 1
    assert finished["finished_at"]
    results = await get_results(client, auth_headers, pid, run["id"])
    assert len(results) == finished["completed"]
    async with session_factory() as session:
        row = await session.get(EvalRun, uuid.UUID(run["id"]))
        assert row is not None
        assert row.cancel_requested


async def test_cancel_requested_before_start(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    drain_jobs: DrainJobs,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    pid, kb_id = await make_kb(client, auth_headers, drain_jobs)
    flow = await save_flow(client, auth_headers, pid, kb_id)
    dataset = await create_dataset(client, auth_headers, pid, cases=CASES[:2])
    run = await start_run(
        client,
        auth_headers,
        pid,
        {"dataset_id": dataset["id"], "target": {"kind": "flow", "flow_id": flow["id"]}},
    )
    # Mark it running with cancellation requested: the runner must stop before any case.
    async with session_factory() as session, session.begin():
        await session.execute(
            update(EvalRun)
            .where(EvalRun.id == uuid.UUID(run["id"]))
            .values(status="running", cancel_requested=True)
        )
    await drain_jobs()
    finished = await get_run(client, auth_headers, pid, run["id"])
    assert finished["status"] == "cancelled"
    assert finished["completed"] == 0
    async with session_factory() as session:
        assert list(await session.scalars(select(Run))) == []


class JudgeLLM(LLMProvider):
    """A configured (non-demo) model returning fixed judge scores."""

    provider_id = "judge-fake"
    display_name = "Judge"
    supports_temperature = True
    local_demo = False

    def __init__(self, payload: str) -> None:
        self.payload = payload
        self.requests: list[LLMRequest] = []

    @property
    def models(self) -> list[str]:
        return ["judge-1"]

    @property
    def default_model(self) -> str:
        return "judge-1"

    @property
    def configured(self) -> bool:
        return True

    async def generate(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        return LLMResponse(text=self.payload, model="judge-1", finish_reason="stop")


async def test_judge_metrics(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    drain_jobs: DrainJobs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pid, kb_id = await make_kb(client, auth_headers, drain_jobs)
    dataset = await create_dataset(client, auth_headers, pid, cases=CASES[:1])
    body = {
        "dataset_id": dataset["id"],
        "target": pipeline_target(kb_id),
        "config": {"judge": True},
    }

    # Local demo mode (no keys): judge metrics are explicit errors, never zeros.
    demo = await start_run(client, auth_headers, pid, body)
    await drain_jobs()
    metrics = (await get_results(client, auth_headers, pid, demo["id"]))[0]["metrics"]
    assert metrics["judge_faithfulness"] == {
        "value": None,
        "error": "No judge model configured (add a Gemini key)",
    }
    assert metrics["judge_relevance"]["value"] is None
    summary = (await get_run(client, auth_headers, pid, demo["id"]))["summary"]
    assert summary["metrics"]["judge_relevance"] == {"mean": None, "count": 0, "errors": 1}

    judge = JudgeLLM(json.dumps({"faithfulness": 5, "relevance": 4}))

    async def fake_auto(*args: Any, **kwargs: Any) -> LLMProvider:
        return judge

    monkeypatch.setattr(runner, "auto_llm_provider", fake_auto)
    scored = await start_run(client, auth_headers, pid, body)
    await drain_jobs()
    metrics = (await get_results(client, auth_headers, pid, scored["id"]))[0]["metrics"]
    assert metrics["judge_faithfulness"] == {"value": 1.0, "error": None}
    assert metrics["judge_relevance"] == {"value": 0.75, "error": None}
    assert judge.requests
    assert "QUESTION" in judge.requests[0].messages[0].content

    judge.payload = json.dumps({"faithfulness": 9, "relevance": "great"})
    invalid = await start_run(client, auth_headers, pid, body)
    await drain_jobs()
    metrics = (await get_results(client, auth_headers, pid, invalid["id"]))[0]["metrics"]
    assert metrics["judge_faithfulness"]["value"] is None
    assert "faithfulness" in metrics["judge_faithfulness"]["error"]
    assert metrics["judge_relevance"]["value"] is None
    assert (await get_run(client, auth_headers, pid, invalid["id"]))["status"] == "succeeded"


async def test_cancel_propagates_to_the_flow_run_in_progress(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    drain_jobs: DrainJobs,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pid, kb_id = await make_kb(client, auth_headers, drain_jobs)
    flow = await save_flow(client, auth_headers, pid, kb_id)
    dataset = await create_dataset(client, auth_headers, pid, cases=CASES[:2])
    run = await start_run(
        client,
        auth_headers,
        pid,
        {"dataset_id": dataset["id"], "target": {"kind": "flow", "flow_id": flow["id"]}},
    )
    real_execute_run = runner.execute_run

    async def cancel_mid_run(run_id: uuid.UUID, *args: Any, **kwargs: Any) -> None:
        response = await client.post(f"{runs_url(pid)}/{run['id']}/cancel", headers=auth_headers)
        assert response.json()["status"] == "running"
        for _ in range(100):  # the runner's watcher forwards the request to the flow run
            async with session_factory() as session:
                if await session.scalar(select(Run.cancel_requested).where(Run.id == run_id)):
                    break
            await asyncio.sleep(0.05)
        else:
            pytest.fail("cancellation was not forwarded to the flow run")
        await real_execute_run(run_id, *args, **kwargs)

    monkeypatch.setattr(runner, "execute_run", cancel_mid_run)
    await drain_jobs()
    finished = await get_run(client, auth_headers, pid, run["id"])
    assert finished["status"] == "cancelled"
    assert finished["completed"] == 0
    async with session_factory() as session:
        runs = list(await session.scalars(select(Run)))
    assert len(runs) == 1
    assert runs[0].status == "cancelled"
