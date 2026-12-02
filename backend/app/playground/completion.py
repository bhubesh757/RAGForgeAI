"""Run-completion hook: finalizes the pending assistant message of a playground run."""

import uuid
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Document, NodeRun, PlaygroundMessage, Run, RunStatus
from app.nodes.values import AnswerValue
from app.playground.constants import ANSWER_NODE_ID, MessageRole, MessageStatus
from app.public_chat.grounding import compute_grounding, retrieval_contexts
from app.usage.service import record_usage

_MISSING_ANSWER = "The run finished without producing an answer."
_RUN_NOT_SUCCESSFUL = "The run did not complete."
PLAYGROUND_CHANNEL = "playground"
GROUNDING_CONFIG_KEY = "grounding"
"""The grounded badge is kept in the message ``config`` JSON (returned as ``grounding``)."""


async def source_urls(
    session: AsyncSession, document_ids: list[uuid.UUID]
) -> dict[uuid.UUID, str | None]:
    """``source_url`` of each document (``None`` for uploads); missing documents are absent."""
    if not document_ids:
        return {}
    rows = await session.execute(
        select(Document.id, Document.source_url).where(Document.id.in_(set(document_ids)))
    )
    return {document_id: url for document_id, url in rows.all()}


async def _citations_with_urls(session: AsyncSession, answer: AnswerValue) -> list[dict[str, Any]]:
    urls = await source_urls(session, [citation.document_id for citation in answer.citations])
    return [
        {**citation.model_dump(mode="json"), "source_url": urls.get(citation.document_id)}
        for citation in answer.citations
    ]


async def finalize_playground_message(session: AsyncSession, run: Run) -> None:
    """Fill the assistant message linked to ``run`` with the answer, citations and badge."""
    message = await session.scalar(
        select(PlaygroundMessage).where(
            PlaygroundMessage.run_id == run.id,
            PlaygroundMessage.role == MessageRole.ASSISTANT,
        )
    )
    if message is None:
        return
    tokens = (run.metrics or {}).get("total_tokens")
    await record_usage(
        session,
        project_id=run.project_id,
        deployment_id=None,
        api_key_id=None,
        channel=PLAYGROUND_CHANNEL,
        ok=run.status == RunStatus.SUCCEEDED,
        tokens=int(tokens) if isinstance(tokens, int | float) else None,
    )
    if run.status == RunStatus.SUCCEEDED:
        try:
            answer = AnswerValue.model_validate((run.outputs or {}).get(ANSWER_NODE_ID))
        except ValidationError:
            message.status = MessageStatus.FAILED
            message.content = _MISSING_ANSWER
            return
        message.status = MessageStatus.COMPLETE
        message.content = answer.text
        message.citations = await _citations_with_urls(session, answer)
        node_outputs = await session.scalars(
            select(NodeRun.outputs).where(NodeRun.run_id == run.id)
        )
        contexts = retrieval_contexts(node_outputs) or [c.excerpt for c in answer.citations]
        grounding = (
            None
            if answer.finish_reason == "no_context"
            else compute_grounding(answer.text, contexts)
        )
        message.config = {
            **(message.config or {}),
            GROUNDING_CONFIG_KEY: grounding.model_dump(mode="json") if grounding else None,
        }
        return
    message.status = MessageStatus.FAILED
    message.content = str((run.error or {}).get("message") or _RUN_NOT_SUCCESSFUL)
