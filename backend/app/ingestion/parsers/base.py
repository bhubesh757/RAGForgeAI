"""Parser interface: bytes in, ordered text segments (with page/heading hints) out."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


class DocumentParseError(Exception):
    """Parsing failed; ``message`` is safe to show to users."""

    def __init__(self, message: str) -> None:
        """Create the error with a client-safe message."""
        super().__init__(message)
        self.message = message


@dataclass(frozen=True)
class TextSegment:
    """A run of extracted text with optional location hints."""

    text: str
    page: int | None = None
    heading: str | None = None


@dataclass(frozen=True)
class ParsedDocument:
    """Parser output: ordered segments plus format-specific document metadata."""

    segments: list[TextSegment]
    metadata: dict[str, Any] = field(default_factory=dict)


class ExtractionBudget:
    """Tracks extracted characters and aborts parsing once the limit is exceeded."""

    def __init__(self, max_chars: int) -> None:
        """Allow at most ``max_chars`` extracted characters."""
        self._max_chars = max_chars
        self._used = 0

    def consume(self, text: str) -> str:
        """Account for ``text`` and return it, or raise DocumentParseError if over budget."""
        self._used += len(text)
        if self._used > self._max_chars:
            raise DocumentParseError(
                f"Extracted text exceeds the limit of {self._max_chars} characters"
            )
        return text


class DocumentParser(ABC):
    """Extracts text from one document format. Runs in a worker thread."""

    @abstractmethod
    def parse(self, data: bytes, budget: ExtractionBudget) -> ParsedDocument:
        """Parse ``data``; raise DocumentParseError for malformed input."""
