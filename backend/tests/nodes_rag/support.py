"""Execution-context helpers for RAG node tests."""

import uuid
from typing import Any, cast

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.nodes.contract import NodeExecutionContext


class LogSink:
    """Collects ``emit_log`` calls."""

    def __init__(self) -> None:
        self.lines: list[tuple[str, str]] = []

    async def __call__(self, level: str, message: str) -> None:
        self.lines.append((level, message))


def make_context(
    settings: Settings,
    *,
    project_id: uuid.UUID | None = None,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    logs: LogSink | None = None,
) -> NodeExecutionContext:
    """A context for nodes; ``session_factory`` may be omitted for nodes that need no DB."""
    return NodeExecutionContext(
        run_id=uuid.uuid4(),
        project_id=project_id or uuid.uuid4(),
        node_id="node-1",
        settings=settings,
        session_factory=cast(Any, session_factory),
        emit_log=logs or LogSink(),
    )
