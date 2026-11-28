"""Maps each document format to its parser."""

from app.ingestion.formats import DocumentFormat
from app.ingestion.parsers.base import DocumentParser
from app.ingestion.parsers.csv_parser import CsvParser
from app.ingestion.parsers.docx_parser import DocxParser
from app.ingestion.parsers.pdf_parser import PdfParser
from app.ingestion.parsers.text_parser import MarkdownParser, PlainTextParser

_PARSERS: dict[DocumentFormat, DocumentParser] = {
    DocumentFormat.PDF: PdfParser(),
    DocumentFormat.DOCX: DocxParser(),
    DocumentFormat.TEXT: PlainTextParser(),
    DocumentFormat.MARKDOWN: MarkdownParser(),
    DocumentFormat.CSV: CsvParser(),
}


def get_parser(document_format: DocumentFormat) -> DocumentParser:
    """Return the parser for ``document_format`` (every format has one)."""
    return _PARSERS[document_format]
