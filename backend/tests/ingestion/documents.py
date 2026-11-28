"""Generators for small test documents (PDF via reportlab, DOCX via python-docx)."""

import io
import zipfile

import docx
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

PDF_TEXT_TOP_Y = 720
PDF_TEXT_X = 72
PDF_LINE_HEIGHT = 16


def make_pdf(pages: list[list[str]], title: str | None = None, encrypt: str | None = None) -> bytes:
    """A PDF with one page per entry, each page drawing its lines of text."""
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=letter, encrypt=encrypt)
    if title:
        pdf.setTitle(title)
    for lines in pages:
        y = PDF_TEXT_TOP_Y
        for line in lines:
            pdf.drawString(PDF_TEXT_X, y, line)
            y -= PDF_LINE_HEIGHT
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def make_docx(
    paragraphs: list[tuple[str, str | None]],
    table: list[list[str]] | None = None,
    title: str | None = None,
) -> bytes:
    """A DOCX with ``(text, style)`` paragraphs (style e.g. ``"Heading 1"``) and a table."""
    document = docx.Document()
    if title:
        document.core_properties.title = title
    for text, style in paragraphs:
        document.add_paragraph(text, style=style)
    if table:
        grid = document.add_table(rows=len(table), cols=len(table[0]))
        for row_index, row in enumerate(table):
            for col_index, value in enumerate(row):
                grid.cell(row_index, col_index).text = value
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def make_zip(entries: dict[str, bytes]) -> bytes:
    """A deflate-compressed zip containing ``entries``."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return buffer.getvalue()
