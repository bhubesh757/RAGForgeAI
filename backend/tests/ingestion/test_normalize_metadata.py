"""Normalization, segment assembly and metadata extraction."""

from app.ingestion.chunking import chunk_text
from app.ingestion.formats import DocumentFormat
from app.ingestion.metadata import chunk_metadata, document_metadata
from app.ingestion.normalize import SEGMENT_SEPARATOR, assemble_text, normalize_text
from app.ingestion.parsers.base import ParsedDocument, TextSegment


def test_normalize_text() -> None:
    raw = "Café\r\nline  \t\r\n\n\n\nnext\x07 line\x00\n  "
    assert normalize_text(raw) == "Café\nline\n\nnext line"


def test_assemble_skips_blank_segments_and_records_spans() -> None:
    parsed = ParsedDocument(
        segments=[
            TextSegment("Page one.", page=1),
            TextSegment("   ", page=2),
            TextSegment("Page three.\r\n", page=3, heading="H"),
        ]
    )
    assembled = assemble_text(parsed)
    assert assembled.text == "Page one." + SEGMENT_SEPARATOR + "Page three."
    first, second = assembled.spans
    assert assembled.text[first.start : first.end] == "Page one."
    assert assembled.text[second.start : second.end] == "Page three."
    assert (second.page, second.heading) == (3, "H")


def test_chunk_metadata_maps_pages_and_heading() -> None:
    parsed = ParsedDocument(
        segments=[
            TextSegment("alpha " * 20, page=1, heading="Intro"),
            TextSegment("beta " * 20, page=2, heading="Body"),
        ]
    )
    assembled = assemble_text(parsed)
    [spanning] = chunk_text(assembled.text, 300, 0)
    assert chunk_metadata(spanning, assembled) == {
        "page_start": 1,
        "page_end": 2,
        "heading": "Intro",
    }
    first, second = chunk_text(assembled.text, 150, 0)
    assert chunk_metadata(first, assembled) == {"page_start": 1, "page_end": 1, "heading": "Intro"}
    assert chunk_metadata(second, assembled) == {"page_start": 2, "page_end": 2, "heading": "Body"}


def test_chunk_metadata_without_pages_or_headings_is_empty() -> None:
    assembled = assemble_text(ParsedDocument(segments=[TextSegment("plain text")]))
    [chunk] = chunk_text(assembled.text, 100, 0)
    assert chunk_metadata(chunk, assembled) == {}


def test_document_metadata_merges_parser_metadata() -> None:
    parsed = ParsedDocument(segments=[], metadata={"page_count": 3, "title": "T"})
    assert document_metadata("a.pdf", DocumentFormat.PDF, parsed, "abc") == {
        "page_count": 3,
        "title": "T",
        "filename": "a.pdf",
        "format": "pdf",
        "char_count": 3,
    }
