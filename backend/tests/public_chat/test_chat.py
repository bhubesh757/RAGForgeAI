"""Public and API-key chat: answers, memory, transcripts, feedback, limits and usage."""

import uuid
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.db.models import Run, UsageDaily
from app.nodes.rag.prompt_template import CHAT_CONTEXT_RUN_INPUT
from app.public_chat import service as chat_service
from tests.api_keys.helpers import bearer, create_api_key
from tests.conftest import DrainJobs
from tests.public_chat.helpers import ChatSetup, enable_share, public_url, rag_deployment

pytestmark = pytest.mark.integration


async def _ask(
    client: httpx.AsyncClient, public_id: str, message: str, conversation_id: str | None = None
) -> httpx.Response:
    body: dict[str, Any] = {"message": message}
    if conversation_id:
        body["conversation_id"] = conversation_id
    return await client.post(f"{public_url(public_id)}/messages", json=body)


async def _shared(
    client: httpx.AsyncClient, headers: dict[str, str], drain_jobs: DrainJobs, **share: Any
) -> tuple[ChatSetup, str]:
    setup = await rag_deployment(client, headers, drain_jobs)
    out = await enable_share(client, headers, setup, **share)
    return setup, str(out["public_id"])


async def test_public_chat_answers_with_citations_and_memory(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    drain_jobs: DrainJobs,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    setup, public_id = await _shared(client, auth_headers, drain_jobs)
    first = await _ask(client, public_id, "Where do pelicans nest?")
    assert first.status_code == 200, first.text
    reply = first.json()
    assert set(reply) == {
        "conversation_id",
        "message_id",
        "status",
        "answer",
        "citations",
        "grounding",
        "demo",
        "error",
    }
    assert reply["status"] == "succeeded"
    assert reply["demo"] is True
    assert reply["error"] is None
    assert "northern cliffs" in reply["answer"]
    citation = reply["citations"][0]
    assert set(citation) == {"n", "title", "source_url", "snippet"}
    assert citation["n"] == 1
    assert citation["title"] == "handbook.md"
    assert citation["source_url"] is None
    assert len(citation["snippet"]) <= 300
    assert reply["grounding"]["method"] == "lexical"
    assert reply["grounding"]["label"] == "grounded"
    assert 0 <= reply["grounding"]["score"] <= 1
    # No internals in the public reply.
    for leak in ("run_id", "trace", "node", "prompt", "storage"):
        assert leak not in first.text

    follow = await _ask(client, public_id, "What do they eat?", reply["conversation_id"])
    assert follow.status_code == 200
    assert follow.json()["conversation_id"] == reply["conversation_id"]

    async with session_factory() as session:
        runs = list(await session.scalars(select(Run).order_by(Run.created_at)))
    chat_runs = [r for r in runs if r.source == "deployment"]
    assert len(chat_runs) == 2
    assert all(r.channel == "share" for r in chat_runs)
    assert all(str(r.deployment_id) == setup.deployment["id"] for r in chat_runs)
    context = chat_runs[1].inputs[CHAT_CONTEXT_RUN_INPUT]
    assert context["message"] == "What do they eat?"
    assert context["history"].startswith("User: Where do pelicans nest?\nAssistant: ")
    assert context["retrieval_query"] == "Where do pelicans nest?\nWhat do they eat?"
    assert CHAT_CONTEXT_RUN_INPUT not in chat_runs[0].inputs[CHAT_CONTEXT_RUN_INPUT]["history"]

    # Restore after reload (public view: no run ids or feedback).
    restored = await client.get(f"{public_url(public_id)}/conversations/{reply['conversation_id']}")
    assert restored.status_code == 200
    messages = restored.json()["messages"]
    assert [m["role"] for m in messages] == ["user", "assistant", "user", "assistant"]
    assert "run_id" not in messages[1]
    assert "feedback" not in messages[1]

    # Feedback on an answer (not on a user message).
    rate = await client.post(
        f"{public_url(public_id)}/messages/{reply['message_id']}/feedback", json={"rating": 1}
    )
    assert rate.status_code == 204
    user_msg = messages[0]["id"]
    bad = await client.post(
        f"{public_url(public_id)}/messages/{user_msg}/feedback", json={"rating": -1}
    )
    assert bad.status_code == 404

    # Owner transcript.
    listing = await client.get(setup.conversations_url, headers=auth_headers)
    assert listing.status_code == 200
    data = listing.json()
    assert data["total"] == 1
    item = data["items"][0]
    assert item["channel"] == "share"
    assert item["message_count"] == 4
    assert item["preview"] == "Where do pelicans nest?"
    detail = await client.get(f"{setup.conversations_url}/{item['id']}", headers=auth_headers)
    assert detail.status_code == 200
    owner_messages = detail.json()["messages"]
    assert owner_messages[1]["feedback"] == 1
    assert owner_messages[1]["run_id"] == str(chat_runs[0].id)
    assert owner_messages[1]["grounding"]["label"] == "grounded"

    usage = await client.get(setup.share_url, headers=auth_headers)
    assert usage.json()["usage_today"]["messages"] == 2

    assert (
        await client.delete(f"{setup.conversations_url}/{item['id']}", headers=auth_headers)
    ).status_code == 204
    assert (await client.get(setup.conversations_url, headers=auth_headers)).json()["total"] == 0
    gone = await client.get(f"{public_url(public_id)}/conversations/{reply['conversation_id']}")
    assert gone.status_code == 404


async def test_conversations_are_bound_to_their_share(
    client: httpx.AsyncClient, auth_headers: dict[str, str], drain_jobs: DrainJobs
) -> None:
    _, first_id = await _shared(client, auth_headers, drain_jobs)
    _, other_id = await _shared(client, auth_headers, drain_jobs)
    reply = (await _ask(client, first_id, "Where do pelicans nest?")).json()
    stolen = await _ask(client, other_id, "hi", reply["conversation_id"])
    assert stolen.status_code == 404
    assert (
        await client.get(f"{public_url(other_id)}/conversations/{reply['conversation_id']}")
    ).status_code == 404
    assert (
        await client.post(
            f"{public_url(other_id)}/messages/{reply['message_id']}/feedback", json={"rating": 1}
        )
    ).status_code == 404
    unknown = await _ask(client, first_id, "hi", str(uuid.uuid4()))
    assert unknown.status_code == 404


async def test_message_validation_and_conversation_limits(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    drain_jobs: DrainJobs,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    setup, public_id = await _shared(client, auth_headers, drain_jobs)
    for body in ({"message": ""}, {"message": "x" * 2001}, {"message": "hi", "extra": 1}):
        response = await client.post(f"{public_url(public_id)}/messages", json=body)
        assert response.status_code == 422, body
    blank = await _ask(client, public_id, "   ")
    assert blank.status_code == 422

    monkeypatch.setattr(settings, "conversation_max_messages", 2)
    reply = (await _ask(client, public_id, "Where do pelicans nest?")).json()
    full = await _ask(client, public_id, "And then?", reply["conversation_id"])
    assert full.status_code == 409
    assert full.json()["error"]["code"] == "conversation_full"

    # Oldest conversations are pruned beyond the per-deployment cap.
    monkeypatch.setattr(settings, "conversation_max_per_deployment", 2)
    for _ in range(3):
        assert (await _ask(client, public_id, "Where do pelicans nest?")).status_code == 200
    listing = await client.get(setup.conversations_url, headers=auth_headers)
    assert listing.json()["total"] == 2


async def test_daily_cap_and_rate_limit(
    client: httpx.AsyncClient, auth_headers: dict[str, str], drain_jobs: DrainJobs
) -> None:
    _, public_id = await _shared(client, auth_headers, drain_jobs, daily_message_cap=1)
    assert (await _ask(client, public_id, "Where do pelicans nest?")).status_code == 200
    capped = await _ask(client, public_id, "Again?")
    assert capped.status_code == 429
    assert capped.json()["error"]["code"] == "daily_cap_reached"
    assert int(capped.headers["Retry-After"]) > 0
    assert capped.json()["error"]["details"]["retry_after_seconds"] > 0


async def test_failures_are_generic(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    drain_jobs: DrainJobs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, public_id = await _shared(client, auth_headers, drain_jobs)

    async def explode(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("boom /tmp/ragforge-storage/secret sk-live-123")

    monkeypatch.setattr(chat_service, "execute_sync_run", explode)
    response = await _ask(client, public_id, "Where do pelicans nest?")
    assert response.status_code == 200
    reply = response.json()
    assert reply["status"] == "failed"
    assert reply["answer"] is None
    assert reply["error"]["code"] == "answer_failed"
    assert "boom" not in response.text
    assert "sk-live" not in response.text


async def test_api_key_chat_and_invoke_usage(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    drain_jobs: DrainJobs,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    setup = await rag_deployment(client, auth_headers, drain_jobs)
    key, token = await create_api_key(client, auth_headers, setup.project_id)
    _, other_token = await create_api_key(client, auth_headers, setup.project_id, name="other")
    slug = setup.deployment["slug"]
    url = f"/api/v1/public/deployments/{slug}/chat"

    first = await client.post(
        url, json={"message": "Where do pelicans nest?", "user": "crm-42"}, headers=bearer(token)
    )
    assert first.status_code == 200, first.text
    reply = first.json()
    assert reply["status"] == "succeeded"
    follow = await client.post(
        url,
        json={"message": "What do they eat?", "conversation_id": reply["conversation_id"]},
        headers=bearer(token),
    )
    assert follow.status_code == 200
    other_key = await client.post(
        url,
        json={"message": "hi", "conversation_id": reply["conversation_id"]},
        headers=bearer(other_token),
    )
    assert other_key.status_code == 404
    assert (await client.post(url, json={"message": "hi"})).status_code == 401
    missing = await client.post(
        "/api/v1/public/deployments/nope/chat", json={"message": "hi"}, headers=bearer(token)
    )
    assert missing.status_code == 404

    listing = (await client.get(setup.conversations_url, headers=auth_headers)).json()
    api_items = [i for i in listing["items"] if i["channel"] == "api"]
    assert api_items[0]["external_user"] == "crm-42"
    assert api_items[0]["message_count"] == 4

    invoke = await client.post(
        f"/api/v1/public/deployments/{slug}/invoke",
        json={"inputs": {"question": "Where do pelicans nest?"}},
        headers=bearer(token),
    )
    assert invoke.status_code == 200, invoke.text

    async with session_factory() as session:
        rows = list(await session.scalars(select(UsageDaily)))
        runs = list(await session.scalars(select(Run).where(Run.source == "deployment")))
    by_key = {(str(r.api_key_id), r.channel): r for r in rows}
    usage = by_key[(key["id"], "api")]
    assert usage.requests == 3  # two chat messages + one invoke
    assert usage.errors == 0
    assert all(run.channel == "api" for run in runs)


async def test_paused_deployment_api_chat(
    client: httpx.AsyncClient, auth_headers: dict[str, str], drain_jobs: DrainJobs
) -> None:
    setup = await rag_deployment(client, auth_headers, drain_jobs)
    _, token = await create_api_key(client, auth_headers, setup.project_id)
    await client.patch(
        f"/api/v1/projects/{setup.project_id}/deployments/{setup.deployment['id']}",
        json={"status": "paused"},
        headers=auth_headers,
    )
    response = await client.post(
        f"/api/v1/public/deployments/{setup.deployment['slug']}/chat",
        json={"message": "hi"},
        headers=bearer(token),
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "deployment_paused"
