"""Grounded-answer badge: a lexical heuristic shared by Playground and public chat answers."""

from collections.abc import Iterable, Sequence
from typing import Any, Literal

from pydantic import BaseModel

from app.pipelines.techniques import lexical_groundedness

GROUNDED_THRESHOLD = 0.7
PARTIAL_THRESHOLD = 0.4
GroundingLabel = Literal["grounded", "partial", "not_grounded"]


class Grounding(BaseModel):
    """Share of the answer's content words found in the retrieved context (0-1)."""

    score: float
    label: GroundingLabel
    method: Literal["lexical"] = "lexical"


def label_for(score: float) -> GroundingLabel:
    """Bucket a score into the badge label."""
    if score >= GROUNDED_THRESHOLD:
        return "grounded"
    if score >= PARTIAL_THRESHOLD:
        return "partial"
    return "not_grounded"


def compute_grounding(answer: str | None, contexts: Sequence[str]) -> Grounding | None:
    """The badge for ``answer``; ``None`` without an answer or without any context."""
    texts = [text for text in contexts if text and text.strip()]
    if not answer or not answer.strip() or not texts:
        return None
    score = max(0.0, min(1.0, lexical_groundedness(answer, texts)))
    return Grounding(score=score, label=label_for(score))


def retrieval_contexts(node_outputs: Iterable[dict[str, Any] | None]) -> list[str]:
    """Chunk texts from every ``retrieval`` output among the given node outputs."""
    contexts: list[str] = []
    for outputs in node_outputs:
        retrieval = (outputs or {}).get("retrieval")
        if not isinstance(retrieval, dict):
            continue
        for chunk in retrieval.get("chunks") or []:
            if isinstance(chunk, dict) and isinstance(chunk.get("content"), str):
                contexts.append(chunk["content"])
    return contexts
