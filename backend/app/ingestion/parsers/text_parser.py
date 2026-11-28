"""Plain-text and Markdown parsers.

Markdown is kept as source text (it is readable as-is); ATX headings (``#``..``######``)
start new segments so chunks can carry the heading they belong to.
"""

import re

from app.ingestion.parsers.base import (
    DocumentParseError,
    DocumentParser,
    ExtractionBudget,
    ParsedDocument,
    TextSegment,
)
from app.ingestion.text_decoding import TextDecodingError, decode_text

_MARKDOWN_HEADING = re.compile(r"^ {0,3}#{1,6}[ \t]+(?P<title>.+?)[ \t#]*$")


def _decode(data: bytes, budget: ExtractionBudget) -> str:
    """Decode with the shared text strategy and charge the budget."""
    try:
        return budget.consume(decode_text(data))
    except TextDecodingError as exc:
        raise DocumentParseError(str(exc)) from None


class PlainTextParser(DocumentParser):
    """A text file is one segment."""

    def parse(self, data: bytes, budget: ExtractionBudget) -> ParsedDocument:
        """Decode the whole file."""
        return ParsedDocument(segments=[TextSegment(text=_decode(data, budget))])


class MarkdownParser(DocumentParser):
    """Splits Markdown into one segment per heading section."""

    def parse(self, data: bytes, budget: ExtractionBudget) -> ParsedDocument:
        """Decode and split on ATX headings."""
        text = _decode(data, budget)
        segments: list[TextSegment] = []
        heading: str | None = None
        lines: list[str] = []
        for line in text.splitlines():
            match = _MARKDOWN_HEADING.match(line)
            if match:
                if lines:
                    segments.append(TextSegment(text="\n".join(lines), heading=heading))
                    lines = []
                heading = match.group("title").strip()
            lines.append(line)
        if lines:
            segments.append(TextSegment(text="\n".join(lines), heading=heading))
        headings = [segment.heading for segment in segments if segment.heading]
        metadata = {"title": headings[0]} if headings else {}
        return ParsedDocument(segments=segments, metadata=metadata)
