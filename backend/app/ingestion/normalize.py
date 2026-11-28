"""Text normalization and assembly of parsed segments into one indexed text.

Normalization: Unicode NFC, unified newlines, control characters removed (tab/newline
kept), trailing spaces stripped per line, runs of blank lines collapsed to one blank line.
Segments are normalized individually and joined with a blank line, and the character
span of every segment in the final text is recorded for chunk metadata.
"""

import re
import unicodedata
from dataclasses import dataclass
from typing import Final

from app.ingestion.parsers.base import ParsedDocument

SEGMENT_SEPARATOR = "\n\n"
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_TRAILING_SPACE = re.compile(r"[ \t]+\n")
_EXCESS_BLANK_LINES = re.compile(r"\n{3,}")
_NORMAL_FORM: Final = "NFC"


def normalize_text(text: str) -> str:
    """Normalize one piece of extracted text (see module docstring)."""
    text = unicodedata.normalize(_NORMAL_FORM, text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _CONTROL_CHARS.sub("", text)
    text = _TRAILING_SPACE.sub("\n", text)
    text = _EXCESS_BLANK_LINES.sub("\n\n", text)
    return text.strip()


@dataclass(frozen=True)
class SegmentSpan:
    """Where a parsed segment ended up in the assembled text."""

    start: int
    end: int
    page: int | None
    heading: str | None


@dataclass(frozen=True)
class AssembledText:
    """The normalized document text and its segment spans."""

    text: str
    spans: list[SegmentSpan]


def assemble_text(parsed: ParsedDocument) -> AssembledText:
    """Normalize and join non-empty segments, recording each segment's span."""
    parts: list[str] = []
    spans: list[SegmentSpan] = []
    cursor = 0
    for segment in parsed.segments:
        text = normalize_text(segment.text)
        if not text:
            continue
        if parts:
            cursor += len(SEGMENT_SEPARATOR)
        spans.append(SegmentSpan(cursor, cursor + len(text), segment.page, segment.heading))
        parts.append(text)
        cursor += len(text)
    return AssembledText(text=SEGMENT_SEPARATOR.join(parts), spans=spans)
