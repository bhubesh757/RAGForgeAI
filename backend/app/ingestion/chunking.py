"""Deterministic, boundary-aware fixed-size character chunking with overlap.

Each chunk is at most ``chunk_size`` characters. A chunk preferably ends at the strongest
natural boundary inside its window (paragraph break, then line break, then sentence end,
then whitespace), falling back to a hard cut. The next chunk starts ``chunk_overlap``
characters before the previous end, moved forward to a word start when possible.
Chunks are trimmed of surrounding whitespace, and ``text[char_start:char_end] == content``
always holds.
"""

from dataclasses import dataclass

BOUNDARY_SEPARATORS: tuple[str, ...] = ("\n\n", "\n", ". ", "? ", "! ", " ")
MIN_BOUNDARY_FRACTION = 0.5
"""A boundary is only used if it keeps at least this fraction of the window."""


@dataclass(frozen=True)
class TextChunk:
    """A chunk of text with its offsets in the source text."""

    index: int
    content: str
    char_start: int
    char_end: int


def _validate(chunk_size: int, chunk_overlap: int) -> None:
    """Reject impossible configurations."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be >= 0 and smaller than chunk_size")


def _window_end(text: str, start: int, chunk_size: int) -> int:
    """End offset of the chunk starting at ``start``, preferring natural boundaries."""
    hard_end = min(start + chunk_size, len(text))
    if hard_end == len(text):
        return hard_end
    min_end = start + max(int(chunk_size * MIN_BOUNDARY_FRACTION), 1)
    for separator in BOUNDARY_SEPARATORS:
        position = text.rfind(separator, min_end, hard_end)
        if position != -1:
            return position + len(separator)
    return hard_end


def _next_start(text: str, start: int, end: int, chunk_overlap: int) -> int:
    """Start of the next chunk: overlap back from ``end``, snapped forward to a word start."""
    candidate = max(end - chunk_overlap, start + 1)
    if candidate >= end or candidate == 0 or text[candidate - 1].isspace():
        return candidate
    space = text.find(" ", candidate, end)
    newline = text.find("\n", candidate, end)
    boundaries = [position for position in (space, newline) if position != -1]
    return min(boundaries) + 1 if boundaries else candidate


def chunk_text(text: str, chunk_size: int, chunk_overlap: int) -> list[TextChunk]:
    """Split ``text`` into chunks (empty or whitespace-only text yields no chunks).

    Raises:
        ValueError: if ``chunk_size``/``chunk_overlap`` are invalid.
    """
    _validate(chunk_size, chunk_overlap)
    chunks: list[TextChunk] = []
    start = 0
    while start < len(text):
        end = _window_end(text, start, chunk_size)
        content_start, content_end = start, end
        while content_start < content_end and text[content_start].isspace():
            content_start += 1
        while content_end > content_start and text[content_end - 1].isspace():
            content_end -= 1
        if content_end > content_start and (not chunks or content_end > chunks[-1].char_end):
            chunks.append(
                TextChunk(
                    index=len(chunks),
                    content=text[content_start:content_end],
                    char_start=content_start,
                    char_end=content_end,
                )
            )
        if end >= len(text):
            break
        start = _next_start(text, start, end, chunk_overlap)
    return chunks
