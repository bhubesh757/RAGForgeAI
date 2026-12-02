"""Imported pages cite back to their URL; Playground answers carry a grounded badge."""

from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import UsageDaily
from tests.api.helpers import API, create_project
from tests.conftest import DrainJobs
from tests.sources.helpers import FakeSite, create_kb, html_page, install, sources_url

pytestmark = pytest.mark.integration

PAGE = "https://birds.example.com/herons"


async def _ask_playground(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    drain_jobs: DrainJobs,
    pid: str,
    kb: str,
    question: str,
) -> dict[str, Any]:
    sessions = f"{API}/projects/{pid}/playground/sessions"
    sid = (await client.post(sessions, json={"knowledge_base_id": kb}, headers=headers)).json()[
        "id"
    ]
    asked = await client.post(
        f"{sessions}/{sid}/messages",
        json={"question": question, "knowledge_base_id": kb},
        headers=headers,
    )
    assert asked.status_code in (200, 201, 202), asked.text
    assert asked.json()["assistant_message"]["grounding"] is None  # pending
    await drain_jobs()
    messages = (await client.get(f"{sessions}/{sid}/messages", headers=headers)).json()["items"]
    answer: dict[str, Any] = messages[-1]
    assert answer["role"] == "assistant"
    return answer


async def test_playground_citation_links_to_page_with_grounding(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    drain_jobs: DrainJobs,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install(
        monkeypatch,
        FakeSite(
            {PAGE: html_page("Herons", "Grey herons stand still in shallow water to hunt fish.")}
        ),
    )
    pid = await create_project(client, auth_headers)
    kb = await create_kb(client, auth_headers, pid)
    await client.post(
        sources_url(pid, kb), json={"kind": "page", "url": PAGE}, headers=auth_headers
    )
    await drain_jobs()

    answer = await _ask_playground(
        client, auth_headers, drain_jobs, pid, kb, "How do herons hunt fish?"
    )
    assert answer["status"] == "complete"
    citation = answer["citations"][0]
    assert citation["source_url"] == PAGE
    assert citation["document_name"] == "Herons"
    assert answer["grounding"]["label"] == "grounded"
    assert answer["grounding"]["method"] == "lexical"
    assert "grounding" not in answer["config"]

    async with session_factory() as session:
        usage = list(await session.scalars(select(UsageDaily)))
    assert [(u.channel, u.requests, u.errors) for u in usage] == [("playground", 1, 0)]


async def test_public_chat_citation_links_to_page(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    drain_jobs: DrainJobs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install(
        monkeypatch,
        FakeSite(
            {PAGE: html_page("Herons", "Grey herons stand still in shallow water to hunt fish.")}
        ),
    )
    pid = await create_project(client, auth_headers)
    kb = await create_kb(client, auth_headers, pid)
    await client.post(
        sources_url(pid, kb), json={"kind": "page", "url": PAGE}, headers=auth_headers
    )
    await drain_jobs()
    flow = await client.post(
        f"{API}/projects/{pid}/flows/from-template",
        json={"template_id": "rag-qa", "name": "QA", "knowledge_base_id": kb},
        headers=auth_headers,
    )
    deployment = await client.post(
        f"{API}/projects/{pid}/deployments",
        json={"flow_id": flow.json()["id"], "name": "Birds"},
        headers=auth_headers,
    )
    share = await client.put(
        f"{API}/projects/{pid}/deployments/{deployment.json()['id']}/share",
        json={"enabled": True},
        headers=auth_headers,
    )
    reply = await client.post(
        f"{API}/public/chat/{share.json()['public_id']}/messages",
        json={"message": "How do herons hunt fish?"},
    )
    assert reply.status_code == 200, reply.text
    citation = reply.json()["citations"][0]
    assert citation == {
        "n": 1,
        "title": "Herons",
        "source_url": PAGE,
        "snippet": citation["snippet"],
    }
    assert "shallow water" in citation["snippet"]
