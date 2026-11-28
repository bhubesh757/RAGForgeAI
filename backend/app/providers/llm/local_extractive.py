"""Local extractive "LLM" (local demo): no model, answers by quoting the top sources.

It lets the full RAG slice run without credentials. The answer is deterministic, cites
sources with ``[n]`` markers and says plainly that it is an extract, not a generated answer.
"""

from app.providers.llm.base import LLMProvider, LLMRequest, LLMResponse

LOCAL_EXTRACTIVE_PROVIDER_ID = "local-extractive"
LOCAL_EXTRACTIVE_MODEL = "extractive-v1"
_DISPLAY_NAME = "Local extractive answers (local demo, no model)"
LOCAL_EXTRACTIVE_MAX_SOURCES = 3
_FINISH_REASON = "extractive"
ANSWER_PREFIX = "Based on the retrieved sources:"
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
        sources = sorted(request.sources, key=lambda source: source.label)
        top = sources[:LOCAL_EXTRACTIVE_MAX_SOURCES]
        if not top:
            text = NO_SOURCES_ANSWER
        else:
            lines = [ANSWER_PREFIX]
            lines.extend(f"- {source.excerpt.strip()} [{source.label}]" for source in top)
            text = "\n".join(lines)
        return LLMResponse(
            text=text, model=LOCAL_EXTRACTIVE_MODEL, finish_reason=_FINISH_REASON, usage=None
        )
