"""Playground sessions/messages end to end through the shared runtime (fake RAG nodes)."""

import uuid

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import KnowledgeBase
from app.nodes.registry import NodeRegistry
from tests.api.helpers import API, create_project

pytestmark = pytest.mark.integration


async def _knowledge_base(
    session_factory: async_sessionmaker[AsyncSession], project_id: str
) -> str:
    async with session_factory() as session:
        kb = KnowledgeBase(
            project_id=uuid.UUID(project_id),
            name="KB",
            description="",
            embedding_provider="local-hash",
            embedding_model="local-hash",
            embedding_dimension=384,
            chunk_size=1000,
            chunk_overlap=100,
        )
        session.add(kb)
        await session.commit()
        return str(kb.id)


async def test_ask_question_end_to_end(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
    drain_jobs,
    fake_registry: NodeRegistry,
) -> None:
    pid = await create_project(client, auth_headers)
    kb_id = await _knowledge_base(session_factory, pid)
    session = await client.post(
        f"{API}/projects/{pid}/playground/sessions",
        json={"title": "Chat", "knowledge_base_id": kb_id},
        headers=auth_headers,
    )
    assert session.status_code == 201
    sid = session.json()["id"]
    assert [
        s["id"]
        for s in (
            await client.get(f"{API}/projects/{pid}/playground/sessions", headers=auth_headers)
        ).json()["items"]
    ] == [sid]

    asked = await client.post(
        f"{API}/projects/{pid}/playground/sessions/{sid}/messages",
        json={
            "question": "What is RAG?",
            "knowledge_base_id": kb_id,
            "config": {"top_k": 2, "model": "m1"},
        },
        headers=auth_headers,
    )
    assert asked.status_code == 202, asked.text
    body = asked.json()
    assert body["user_message"]["role"] == "user"
    assert body["assistant_message"]["status"] == "pending"
    assert body["run"]["source"] == "playground"
    assert body["run"]["inputs"] == {"question": "What is RAG?"}
    rid = body["run"]["id"]

    await drain_jobs()
    messages = (
        await client.get(
            f"{API}/projects/{pid}/playground/sessions/{sid}/messages", headers=auth_headers
        )
    ).json()["items"]
    assert [m["role"] for m in messages] == ["user", "assistant"]
    answer = messages[1]
    assert answer["status"] == "complete"
    assert answer["content"] == "Answer: What is RAG? [1]"
    assert answer["citations"][0]["document_name"] == "fake.txt"
    assert answer["config"]["top_k"] == 2
    run = (await client.get(f"{API}/projects/{pid}/runs/{rid}", headers=auth_headers)).json()
    assert run["status"] == "succeeded"
    assert run["metrics"]["total_tokens"] == 7
    assert {n["node_id"] for n in run["node_runs"]} == {
        "question",
        "knowledge_base",
        "retriever",
        "prompt",
        "llm",
        "answer",
    }
    llm = next(n for n in run["graph_snapshot"]["nodes"] if n["id"] == "llm")
    assert llm["config"] == {"model": "m1"}

    feedback = await client.post(
        f"{API}/projects/{pid}/playground/sessions/{sid}/messages/{answer['id']}/feedback",
        json={"rating": -1},
        headers=auth_headers,
    )
    assert feedback.status_code == 200
    assert feedback.json()["feedback"] == -1
    bad_feedback = await client.post(
        f"{API}/projects/{pid}/playground/sessions/{sid}/messages/{messages[0]['id']}/feedback",
        json={"rating": 1},
        headers=auth_headers,
    )
    assert bad_feedback.status_code == 422
    invalid_rating = await client.post(
        f"{API}/projects/{pid}/playground/sessions/{sid}/messages/{answer['id']}/feedback",
        json={"rating": 5},
        headers=auth_headers,
    )
    assert invalid_rating.status_code == 422

    cleared = await client.delete(
        f"{API}/projects/{pid}/playground/sessions/{sid}/messages", headers=auth_headers
    )
    assert cleared.status_code == 204
    assert (
        await client.get(
            f"{API}/projects/{pid}/playground/sessions/{sid}/messages", headers=auth_headers
        )
    ).json()["items"] == []
    assert (
        await client.delete(f"{API}/projects/{pid}/playground/sessions/{sid}", headers=auth_headers)
    ).status_code == 204


async def test_failed_run_marks_assistant_message_failed(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
    drain_jobs,
    fake_registry: NodeRegistry,
) -> None:
    pid = await create_project(client, auth_headers)
    kb_id = await _knowledge_base(session_factory, pid)
    sid = (
        await client.post(
            f"{API}/projects/{pid}/playground/sessions", json={}, headers=auth_headers
        )
    ).json()["id"]
    await client.post(
        f"{API}/projects/{pid}/playground/sessions/{sid}/messages",
        json={"question": "please fail", "knowledge_base_id": kb_id},
        headers=auth_headers,
    )
    await drain_jobs()
    messages = (
        await client.get(
            f"{API}/projects/{pid}/playground/sessions/{sid}/messages", headers=auth_headers
        )
    ).json()["items"]
    assert messages[1]["status"] == "failed"
    assert "fake model refused" in messages[1]["content"]


async def test_cancelled_queued_question_finalizes_message(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
    fake_registry: NodeRegistry,
) -> None:
    pid = await create_project(client, auth_headers)
    kb_id = await _knowledge_base(session_factory, pid)
    sid = (
        await client.post(
            f"{API}/projects/{pid}/playground/sessions", json={}, headers=auth_headers
        )
    ).json()["id"]
    asked = await client.post(
        f"{API}/projects/{pid}/playground/sessions/{sid}/messages",
        json={"question": "q", "knowledge_base_id": kb_id},
        headers=auth_headers,
    )
    rid = asked.json()["run"]["id"]
    await client.post(f"{API}/projects/{pid}/runs/{rid}/cancel", headers=auth_headers)
    messages = (
        await client.get(
            f"{API}/projects/{pid}/playground/sessions/{sid}/messages", headers=auth_headers
        )
    ).json()["items"]
    assert messages[1]["status"] == "failed"
    assert messages[1]["content"] == "The run was cancelled"


async def test_question_validation(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
    fake_registry: NodeRegistry,
) -> None:
    pid = await create_project(client, auth_headers)
    kb_id = await _knowledge_base(session_factory, pid)
    sid = (
        await client.post(
            f"{API}/projects/{pid}/playground/sessions", json={}, headers=auth_headers
        )
    ).json()["id"]
    url = f"{API}/projects/{pid}/playground/sessions/{sid}/messages"
    blank = await client.post(
        url, json={"question": "   ", "knowledge_base_id": kb_id}, headers=auth_headers
    )
    assert blank.status_code == 422
    other_kb = await client.post(
        url, json={"question": "q", "knowledge_base_id": str(uuid.uuid4())}, headers=auth_headers
    )
    assert other_kb.status_code == 404
    bad_config = await client.post(
        url,
        json={"question": "q", "knowledge_base_id": kb_id, "config": {"top_k": 0}},
        headers=auth_headers,
    )
    assert bad_config.status_code == 422
    missing_session = await client.post(
        f"{API}/projects/{pid}/playground/sessions/{uuid.uuid4()}/messages",
        json={"question": "q", "knowledge_base_id": kb_id},
        headers=auth_headers,
    )
    assert missing_session.status_code == 404
