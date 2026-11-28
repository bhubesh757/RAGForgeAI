"""Run-completion hook: finalizes the pending assistant message of a playground run."""

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import PlaygroundMessage, Run, RunStatus
from app.nodes.values import AnswerValue
from app.playground.constants import ANSWER_NODE_ID, MessageRole, MessageStatus

_MISSING_ANSWER = "The run finished without producing an answer."
_RUN_NOT_SUCCESSFUL = "The run did not complete."


async def finalize_playground_message(session: AsyncSession, run: Run) -> None:
    """Fill the assistant message linked to ``run`` with the answer and citations."""
    message = await session.scalar(
        select(PlaygroundMessage).where(
            PlaygroundMessage.run_id == run.id,
            PlaygroundMessage.role == MessageRole.ASSISTANT,
        )
    )
    if message is None:
        return
    if run.status == RunStatus.SUCCEEDED:
        try:
            answer = AnswerValue.model_validate((run.outputs or {}).get(ANSWER_NODE_ID))
        except ValidationError:
            message.status = MessageStatus.FAILED
            message.content = _MISSING_ANSWER
            return
        message.status = MessageStatus.COMPLETE
        message.content = answer.text
        message.citations = [citation.model_dump(mode="json") for citation in answer.citations]
        return
    message.status = MessageStatus.FAILED
    message.content = str((run.error or {}).get("message") or _RUN_NOT_SUCCESSFUL)
