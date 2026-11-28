"""CSV parser: the first row is the header; each data row becomes ``column: value`` text."""

import csv
import io

from app.ingestion.parsers.base import (
    DocumentParseError,
    DocumentParser,
    ExtractionBudget,
    ParsedDocument,
    TextSegment,
)
from app.ingestion.text_decoding import TextDecodingError, decode_text

_FIELD_SEPARATOR = "; "
_KEY_VALUE_SEPARATOR = ": "
_UNNAMED_COLUMN_PREFIX = "column_"


class CsvParser(DocumentParser):
    """Turns rows into self-describing lines so each chunk keeps its column names."""

    def parse(self, data: bytes, budget: ExtractionBudget) -> ParsedDocument:
        """Parse CSV bytes (dialect: standard comma-separated, quoted with ``"``)."""
        try:
            text = decode_text(data)
        except TextDecodingError as exc:
            raise DocumentParseError(str(exc)) from None
        try:
            rows = list(csv.reader(io.StringIO(text, newline="")))
        except csv.Error:
            raise DocumentParseError("Could not parse the CSV file (malformed rows)") from None
        if not rows:
            return ParsedDocument(segments=[], metadata={"row_count": 0, "columns": []})
        header = [name.strip() for name in rows[0]]
        segments: list[TextSegment] = []
        for row in rows[1:]:
            fields = []
            for index, value in enumerate(row):
                value = value.strip()
                if not value:
                    continue
                name = header[index] if index < len(header) and header[index] else None
                fields.append(
                    f"{name or _UNNAMED_COLUMN_PREFIX + str(index + 1)}"
                    f"{_KEY_VALUE_SEPARATOR}{value}"
                )
            if fields:
                segments.append(TextSegment(text=budget.consume(_FIELD_SEPARATOR.join(fields))))
        return ParsedDocument(
            segments=segments, metadata={"row_count": len(rows) - 1, "columns": header}
        )
