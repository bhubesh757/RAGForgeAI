"""PDF text extraction via pypdf (one segment per page, 1-based page numbers).

Malformed files make pypdf raise arbitrary exceptions; :mod:`app.ingestion.parsing`
converts those into :class:`DocumentParseError`.
"""

import io
from typing import Any

from pypdf import PdfReader

from app.ingestion.parsers.base import (
    DocumentParseError,
    DocumentParser,
    ExtractionBudget,
    ParsedDocument,
    TextSegment,
)

_EMPTY_PASSWORD = ""


class PdfParser(DocumentParser):
    """Extracts the text layer of each page. Scanned (image-only) PDFs yield no text."""

    def parse(self, data: bytes, budget: ExtractionBudget) -> ParsedDocument:
        """Parse PDF bytes."""
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(_EMPTY_PASSWORD):
            raise DocumentParseError("PDF is password-protected")
        segments = [
            TextSegment(text=budget.consume(page.extract_text() or ""), page=number)
            for number, page in enumerate(reader.pages, start=1)
        ]
        metadata: dict[str, Any] = {"page_count": len(reader.pages)}
        title = reader.metadata.title if reader.metadata else None
        if title:
            metadata["title"] = str(title)
        return ParsedDocument(segments=segments, metadata=metadata)
