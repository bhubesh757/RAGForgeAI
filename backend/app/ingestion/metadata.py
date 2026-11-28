"""Document- and chunk-level metadata extraction."""

from typing import Any

from app.ingestion.chunking import TextChunk
from app.ingestion.formats import DocumentFormat
from app.ingestion.normalize import AssembledText
from app.ingestion.parsers.base import ParsedDocument


def document_metadata(
    filename: str, document_format: DocumentFormat, parsed: ParsedDocument, text: str
) -> dict[str, Any]:
    """Metadata stored on the document: filename, format, char count + parser metadata."""
    return {
        **parsed.metadata,
        "filename": filename,
        "format": document_format.value,
        "char_count": len(text),
    }


def chunk_metadata(chunk: TextChunk, assembled: AssembledText) -> dict[str, Any]:
    """Page range and heading for ``chunk`` derived from overlapping segment spans.

    ``page_start``/``page_end`` are present only for paged formats (PDF); ``heading`` is
    the heading of the section the chunk starts in, when the format has headings.
    """
    overlapping = [
        span
        for span in assembled.spans
        if span.start < chunk.char_end and span.end > chunk.char_start
    ]
    metadata: dict[str, Any] = {}
    pages = [span.page for span in overlapping if span.page is not None]
    if pages:
        metadata["page_start"] = min(pages)
        metadata["page_end"] = max(pages)
    heading = overlapping[0].heading if overlapping else None
    if heading:
        metadata["heading"] = heading
    return metadata
