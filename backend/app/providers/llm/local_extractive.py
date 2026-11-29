"""Local extractive "LLM" (local demo): no model, answers by quoting the top sources.

It lets the full RAG slice run without credentials. The answer is deterministic, cites
sources with ``[n]`` markers and says plainly that it is an extract, not a generated answer.
"""

from app.nodes.values import CitationSource
from app.orchestration.constants import KNOWLEDGE_BASE_SEARCH_TOOL
from app.providers.llm.base import (
    AgentRole,
    LLMProvider,
    LLMRequest,
    LLMResponse,
    ToolCall,
    ToolCallingRequest,
    ToolCallingResponse,
)

LOCAL_EXTRACTIVE_PROVIDER_ID = "local-extractive"
LOCAL_EXTRACTIVE_MODEL = "extractive-v1"
_DISPLAY_NAME = "Local extractive answers (local demo, no model)"
LOCAL_EXTRACTIVE_MAX_SOURCES = 3
_FINISH_REASON = "extractive"
ANSWER_PREFIX = "Based on the retrieved sources:"
LOCAL_TOOL_CALL_ID = "local-call-1"
LOCAL_QUERY_MAX_CHARS = 1000
TOOL_RESULTS_PREFIX = "Tool results (local extractive demo, no model):"
NO_SOURCES_ANSWER = (
    "No sources were retrieved, so the local extractive demo provider cannot compose an "
    "answer. Configure a real LLM provider to answer without sources."
)


class LocalExtractiveLLMProvider(LLMProvider):
    """Composes an answer from the highest-ranked sources (labeled local demo)."""

    provider_id = LOCAL_EXTRACTIVE_PROVIDER_ID
    display_name = _DISPLAY_NAME
    local_demo = True
    supports_temperature = False
    supports_tools = True

    @property
    def models(self) -> list[str]:
        """The single extractive "model"."""
        return [LOCAL_EXTRACTIVE_MODEL]

    @property
    def default_model(self) -> str:
        """The single extractive "model"."""
        return LOCAL_EXTRACTIVE_MODEL

    @property
    def configured(self) -> bool:
        """Always available."""
        return True

    async def generate(self, request: LLMRequest) -> LLMResponse:
        """Quote up to ``LOCAL_EXTRACTIVE_MAX_SOURCES`` sources (in rank order) with labels."""
        text = _extract(request.sources) or NO_SOURCES_ANSWER
        return LLMResponse(
            text=text, model=LOCAL_EXTRACTIVE_MODEL, finish_reason=_FINISH_REASON, usage=None
        )

    async def generate_with_tools(self, request: ToolCallingRequest) -> ToolCallingResponse:
        """Deterministic demo agent: search the knowledge base once, then answer extractively.

        If a ``knowledge_base_search`` tool is offered and has not been called yet, it is
        called with the first user message as the query. Otherwise the answer quotes the
        gathered sources, or lists the tool results when there are no sources.
        """
        offered = {tool.name for tool in request.tools}
        results = [
            result
            for message in request.messages
            if message.role is AgentRole.TOOL
            for result in message.tool_results
        ]
        searched = any(result.name == KNOWLEDGE_BASE_SEARCH_TOOL for result in results)
        if KNOWLEDGE_BASE_SEARCH_TOOL in offered and not searched:
            query = next(
                (m.content for m in request.messages if m.role is AgentRole.USER and m.content),
                "",
            )
            return ToolCallingResponse(
                tool_calls=[
                    ToolCall(
                        id=LOCAL_TOOL_CALL_ID,
                        name=KNOWLEDGE_BASE_SEARCH_TOOL,
                        arguments={"query": query[:LOCAL_QUERY_MAX_CHARS]},
                    )
                ],
                model=LOCAL_EXTRACTIVE_MODEL,
                finish_reason="tool_use",
            )
        text = _extract(request.sources)
        if not text and results:
            lines = [TOOL_RESULTS_PREFIX]
            lines.extend(f"- {result.name}: {result.content.strip()}" for result in results)
            text = "\n".join(lines)
        return ToolCallingResponse(
            text=text or NO_SOURCES_ANSWER,
            model=LOCAL_EXTRACTIVE_MODEL,
            finish_reason=_FINISH_REASON,
        )


def _extract(sources: list[CitationSource]) -> str:
    """Quote the top sources with ``[n]`` labels; empty string without sources."""
    top = sorted(sources, key=lambda source: source.label)[:LOCAL_EXTRACTIVE_MAX_SOURCES]
    if not top:
        return ""
    lines = [ANSWER_PREFIX]
    lines.extend(f"- {source.excerpt.strip()} [{source.label}]" for source in top)
    return "\n".join(lines)
