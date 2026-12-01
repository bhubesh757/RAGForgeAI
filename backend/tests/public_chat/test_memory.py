"""Conversation memory: history rendering, query condensing and Prompt Template support."""

from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import ConversationMessage, NodeRun
from app.nodes.core.input import RUN_INPUTS_VARIABLE
from app.nodes.rag.prompt_template import (
    CHAT_CONTEXT_RUN_INPUT,
    HISTORY_PREAMBLE,
    chat_context,
    substitute_history,
)
from app.public_chat.service import demo_retrieval_query, render_history
from app.rag.prompt_builder import TemplateError, validate_template
from tests.conftest import DrainJobs
from tests.public_chat.helpers import enable_share, public_url, rag_deployment


def _msg(role: str, content: str) -> ConversationMessage:
    return ConversationMessage(role=role, content=content, created_at=datetime.now(UTC))


def test_render_history_keeps_the_most_recent_turns_within_limits() -> None:
    turns = [_msg("user", f"q{i}") if i % 2 == 0 else _msg("assistant", f"a{i}") for i in range(8)]
    assert render_history(turns, 3, 4000) == "Assistant: a5\nUser: q6\nAssistant: a7"
    assert render_history(turns, 6, 22) == "User: q6\nAssistant: a7"
    long = [_msg("assistant", "x" * 50)]
    assert render_history(long, 6, 10) == "x" * 10
    assert render_history(turns, 0, 4000) == ""


def test_demo_retrieval_query_uses_previous_user_message() -> None:
    turns = [_msg("user", "Where do pelicans nest?"), _msg("assistant", "On cliffs [1]")]
    assert demo_retrieval_query(turns, "Why there?") == "Where do pelicans nest?\nWhy there?"
    assert demo_retrieval_query([], "Hello") == "Hello"


def test_substitute_history_only_replaces_real_history_fields() -> None:
    template = "{history}\n{{history}} {question} {context}"
    rendered, used = substitute_history(template, "User: {hi}")
    assert used
    assert rendered == "User: {{hi}}\n{{history}} {question} {context}"
    validate_template(rendered)
    assert "User: {hi}" in rendered.format(question="q", context="c")
    assert substitute_history("{question}", "x") == ("{question}", False)
    with pytest.raises(TemplateError):
        validate_template(substitute_history("{question} {secret}", "")[0])


def test_chat_context_ignores_non_chat_runs() -> None:
    assert chat_context({}) == {}
    assert chat_context({RUN_INPUTS_VARIABLE: {"in": "x"}}) == {}
    ctx = {RUN_INPUTS_VARIABLE: {CHAT_CONTEXT_RUN_INPUT: {"history": "h", "bad": 1}}}
    assert chat_context(ctx) == {"history": "h"}


@pytest.mark.integration
async def test_history_reaches_prompt_and_retriever(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    drain_jobs: DrainJobs,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    setup = await rag_deployment(client, auth_headers, drain_jobs)
    public_id = (await enable_share(client, auth_headers, setup))["public_id"]
    url = f"{public_url(public_id)}/messages"
    first = (await client.post(url, json={"message": "Where do pelicans nest?"})).json()
    second = await client.post(
        url, json={"message": "What do they eat?", "conversation_id": first["conversation_id"]}
    )
    assert second.status_code == 200

    async with session_factory() as session:
        node_runs = list(await session.scalars(select(NodeRun).order_by(NodeRun.started_at)))
    prompts: list[dict[str, Any]] = [
        n.outputs["prompt"] for n in node_runs if n.node_type == "rag.prompt_template"
    ]
    retrievals = [n.outputs["retrieval"] for n in node_runs if n.node_type == "rag.retriever"]
    # First turn: no history, plain query.
    assert not prompts[0]["messages"][0]["content"].startswith(HISTORY_PREAMBLE)
    assert retrievals[0]["query"] == "Where do pelicans nest?"
    # Follow-up: the earlier turn is in the prompt and in the search query.
    content = prompts[1]["messages"][0]["content"]
    assert content.startswith(HISTORY_PREAMBLE + "User: Where do pelicans nest?")
    assert content.rstrip().endswith("What do they eat?")
    assert retrievals[1]["query"] == "Where do pelicans nest?\nWhat do they eat?"
