"""Parsers per format, including malformed and empty inputs, budget and timeout."""

import asyncio
import time

import pytest

from app.core.config import Settings
from app.ingestion.formats import DocumentFormat
from app.ingestion.parsers.base import (
    DocumentParseError,
    DocumentParser,
    ExtractionBudget,
    ParsedDocument,
)
from app.ingestion.parsers.csv_parser import CsvParser
from app.ingestion.parsers.docx_parser import DocxParser
from app.ingestion.parsers.pdf_parser import PdfParser
from app.ingestion.parsers.text_parser import MarkdownParser, PlainTextParser
from app.ingestion.parsing import parse_document
from tests.ingestion.documents import make_docx, make_pdf, make_zip

BUDGET = 1_000_000


def _budget() -> ExtractionBudget:
    return ExtractionBudget(BUDGET)


def test_pdf_extracts_pages_and_title() -> None:
    data = make_pdf([["First page text"], ["Second page text"]], title="Handbook")
    parsed = PdfParser().parse(data, _budget())
    assert [segment.page for segment in parsed.segments] == [1, 2]
    assert "First page text" in parsed.segments[0].text
    assert "Second page text" in parsed.segments[1].text
    assert parsed.metadata == {"page_count": 2, "title": "Handbook"}


def test_pdf_without_text_layer_yields_empty_segments() -> None:
    parsed = PdfParser().parse(make_pdf([[]]), _budget())
    assert all(not segment.text.strip() for segment in parsed.segments)


async def test_malformed_pdf_raises_parse_error(settings: Settings) -> None:
    with pytest.raises(DocumentParseError, match="pdf file"):
        await parse_document(DocumentFormat.PDF, b"%PDF-1.7\nthis is not really a pdf", settings)


def test_password_protected_pdf_raises_parse_error() -> None:
    data = make_pdf([["secret"]], encrypt="owner-and-user-password")
    with pytest.raises(DocumentParseError, match="password"):
        PdfParser().parse(data, _budget())


def test_docx_paragraphs_headings_and_tables() -> None:
    data = make_docx(
        [
            ("Intro text before any heading.", None),
            ("Installation", "Heading 1"),
            ("Run the installer.", None),
            ("Usage", "Heading 2"),
            ("Call the API.", None),
        ],
        table=[["Name", "Value"], ["alpha", "1"]],
        title="Guide",
    )
    parsed = DocxParser().parse(data, _budget())
    assert [segment.heading for segment in parsed.segments] == [None, "Installation", "Usage"]
    assert parsed.segments[1].text == "Installation\nRun the installer."
    assert "Name | Value" in parsed.segments[2].text
    assert "alpha | 1" in parsed.segments[2].text
    assert parsed.metadata == {"title": "Guide"}


def test_empty_docx_has_no_segments() -> None:
    assert DocxParser().parse(make_docx([]), _budget()).segments == []


async def test_malformed_docx_raises_parse_error(settings: Settings) -> None:
    data = make_zip({"word/document.xml": b"<not-xml", "[Content_Types].xml": b"<x/>"})
    with pytest.raises(DocumentParseError, match="docx file"):
        await parse_document(DocumentFormat.DOCX, data, settings)


def test_plain_text_is_one_segment_and_bom_is_removed() -> None:
    parsed = PlainTextParser().parse("﻿hello world".encode(), _budget())
    assert [segment.text for segment in parsed.segments] == ["hello world"]


def test_utf16_text_with_bom_is_decoded() -> None:
    parsed = PlainTextParser().parse("héllo".encode("utf-16"), _budget())
    assert parsed.segments[0].text == "héllo"


@pytest.mark.parametrize("data", [b"\xc3\x28 invalid utf8", b"abc\x00def"])
def test_non_text_bytes_raise_parse_error(data: bytes) -> None:
    with pytest.raises(DocumentParseError):
        PlainTextParser().parse(data, _budget())


def test_markdown_sections_carry_headings() -> None:
    text = "Preamble line\n# Title\nIntro\n## Part A ##\nA body"
    parsed = MarkdownParser().parse(text.encode(), _budget())
    headings = [segment.heading for segment in parsed.segments]
    assert headings == [None, "Title", "Part A"]
    assert parsed.segments[1].text == "# Title\nIntro"
    assert parsed.metadata == {"title": "Title"}


def test_csv_rows_become_key_value_lines() -> None:
    data = b'name,role,team\nAda,"Engineer, Senior",Core\nBob,,Infra\n,,\n'
    parsed = CsvParser().parse(data, _budget())
    assert [segment.text for segment in parsed.segments] == [
        "name: Ada; role: Engineer, Senior; team: Core",
        "name: Bob; team: Infra",
    ]
    assert parsed.metadata == {"row_count": 3, "columns": ["name", "role", "team"]}


def test_csv_extra_columns_get_generated_names() -> None:
    parsed = CsvParser().parse(b"a\n1,2\n", _budget())
    assert parsed.segments[0].text == "a: 1; column_2: 2"


def test_empty_csv_has_no_segments() -> None:
    assert CsvParser().parse(b"", _budget()).segments == []


def test_malformed_csv_raises_parse_error() -> None:
    oversized_field = b'a\n"' + b"x" * 200_000 + b'"\n'
    with pytest.raises(DocumentParseError):
        CsvParser().parse(oversized_field, _budget())


def test_budget_exceeded_raises_parse_error() -> None:
    with pytest.raises(DocumentParseError, match="exceeds the limit"):
        PlainTextParser().parse(b"x" * 50, ExtractionBudget(10))


async def test_parse_document_enforces_max_extracted_chars(settings: Settings) -> None:
    limited = settings.model_copy(update={"max_extracted_chars": 1000})
    with pytest.raises(DocumentParseError, match="exceeds the limit"):
        await parse_document(DocumentFormat.TEXT, b"y" * 1001, limited)


async def test_parse_document_wraps_unexpected_parser_crash(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Exploding(DocumentParser):
        def parse(self, data: bytes, budget: ExtractionBudget) -> ParsedDocument:
            raise RecursionError("deep")

    monkeypatch.setattr("app.ingestion.parsing.get_parser", lambda _fmt: Exploding())
    with pytest.raises(DocumentParseError, match="may be corrupt"):
        await parse_document(DocumentFormat.PDF, b"%PDF-", settings)


async def test_parse_document_times_out(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Slow(DocumentParser):
        def parse(self, data: bytes, budget: ExtractionBudget) -> ParsedDocument:
            time.sleep(0.5)
            return ParsedDocument(segments=[])

    monkeypatch.setattr("app.ingestion.parsing.get_parser", lambda _fmt: Slow())
    fast = settings.model_copy(update={"parse_timeout_seconds": 0.05})
    with pytest.raises(DocumentParseError, match="time limit"):
        await parse_document(DocumentFormat.TEXT, b"text", fast)
    await asyncio.sleep(0.5)  # let the abandoned thread finish before the loop moves on
