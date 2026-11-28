"""Runs a parser off the event loop with a time limit and an extracted-text budget.

Parsing runs in a worker thread. On timeout the job fails immediately; Python cannot
kill a thread, so a pathological parse may keep using CPU in the background until it
finishes. Process-level isolation is a documented follow-up.
"""

import asyncio

from app.core.config import Settings
from app.ingestion.formats import DocumentFormat
from app.ingestion.parsers.base import DocumentParseError, ExtractionBudget, ParsedDocument
from app.ingestion.parsers.registry import get_parser
from app.observability.logging import get_logger

_logger = get_logger(__name__)


def _parse_sync(document_format: DocumentFormat, data: bytes, max_chars: int) -> ParsedDocument:
    """Parse in the current thread, converting unexpected parser crashes to parse errors."""
    try:
        return get_parser(document_format).parse(data, ExtractionBudget(max_chars))
    except DocumentParseError:
        raise
    except Exception as exc:  # third-party parsers can raise arbitrary errors on bad input
        _logger.warning("parser_crashed", format=document_format.value, error=type(exc).__name__)
        raise DocumentParseError(
            f"Could not parse the {document_format.value} file (it may be corrupt)"
        ) from None


async def parse_document(
    document_format: DocumentFormat, data: bytes, settings: Settings
) -> ParsedDocument:
    """Parse ``data`` within ``settings.parse_timeout_seconds`` and ``max_extracted_chars``."""
    try:
        return await asyncio.wait_for(
            asyncio.to_thread(_parse_sync, document_format, data, settings.max_extracted_chars),
            timeout=settings.parse_timeout_seconds,
        )
    except TimeoutError:
        raise DocumentParseError(
            f"Parsing exceeded the {settings.parse_timeout_seconds:g}s time limit"
        ) from None
