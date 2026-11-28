"""DOCX text extraction via python-docx (paragraphs and tables in document order).

Paragraphs styled as headings start a new segment whose ``heading`` is that text.
Table rows become ``cell | cell | cell`` lines. Malformed files raise arbitrary
exceptions that :mod:`app.ingestion.parsing` converts into parse errors.
"""

import io

import docx
from docx.table import Table

from app.ingestion.parsers.base import (
    DocumentParser,
    ExtractionBudget,
    ParsedDocument,
    TextSegment,
)

_HEADING_STYLE_PREFIXES = ("Heading", "Title")
_TABLE_CELL_SEPARATOR = " | "
_LINE_SEPARATOR = "\n"


def _table_lines(table: Table) -> list[str]:
    """Render table rows as delimited lines (skipping empty rows)."""
    lines = []
    for row in table.rows:
        cells = [cell.text.strip() for cell in row.cells]
        if any(cells):
            lines.append(_TABLE_CELL_SEPARATOR.join(cells))
    return lines


class DocxParser(DocumentParser):
    """Extracts paragraphs/tables from Word documents. Images and embedded objects are ignored."""

    def parse(self, data: bytes, budget: ExtractionBudget) -> ParsedDocument:
        """Parse DOCX bytes."""
        document = docx.Document(io.BytesIO(data))
        segments: list[TextSegment] = []
        heading: str | None = None
        lines: list[str] = []
        for block in document.iter_inner_content():
            if isinstance(block, Table):
                lines.extend(budget.consume(line) for line in _table_lines(block))
                continue
            text = budget.consume(block.text.strip())
            if not text:
                continue
            style_name = block.style.name if block.style is not None else None
            if style_name and style_name.startswith(_HEADING_STYLE_PREFIXES):
                if lines:
                    segments.append(TextSegment(text=_LINE_SEPARATOR.join(lines), heading=heading))
                    lines = []
                heading = text
            lines.append(text)
        if lines:
            segments.append(TextSegment(text=_LINE_SEPARATOR.join(lines), heading=heading))
        title = document.core_properties.title
        return ParsedDocument(segments=segments, metadata={"title": title} if title else {})
