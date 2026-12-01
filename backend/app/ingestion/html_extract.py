"""Readable text from a fetched web page (stdlib ``html.parser``; no JavaScript is run).

The result is plain text with light Markdown structure (``#`` headings, ``-`` list items) so
the normal chunker splits it sensibly. Scripts, styles, navigation, footers, forms and other
chrome are dropped. Page content is untrusted data: it is only ever stored as text and later
delimited as a source in prompts, never interpreted.
"""

import re
from dataclasses import dataclass
from html.parser import HTMLParser

MAX_TITLE_CHARS = 200
_SKIP_TAGS = frozenset(
    {
        "script",
        "style",
        "noscript",
        "template",
        "svg",
        "canvas",
        "iframe",
        "object",
        "nav",
        "footer",
        "form",
        "button",
        "select",
        "head",
    }
)
_VOID_TAGS = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "wbr"}
)
_BLOCK_TAGS = frozenset(
    {
        "address",
        "article",
        "aside",
        "blockquote",
        "dd",
        "div",
        "dl",
        "dt",
        "figcaption",
        "figure",
        "header",
        "main",
        "ol",
        "p",
        "section",
        "table",
        "tr",
        "ul",
        "pre",
    }
)
_HEADINGS = {"h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6}
_SPACES = re.compile("[ \t\r\f\v\u00a0]+")
_MANY_NEWLINES = re.compile(r"\n{3,}")
_CHARSET = re.compile(rb"""charset\s*=\s*["']?([A-Za-z0-9_.:-]+)""", re.IGNORECASE)
_HTML_TYPES = ("text/html", "application/xhtml+xml")


@dataclass(frozen=True)
class ExtractedPage:
    """Title (``None`` when the page has none) and readable text."""

    title: str | None
    text: str


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.title_parts: list[str] = []
        self._skip_stack: list[str] = []
        self._in_title = False
        self._pre_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _VOID_TAGS:
            if tag == "br":
                self.parts.append("\n")
            return
        if tag == "title":
            self._in_title = True
            return
        if self._skip_stack:
            if tag == self._skip_stack[-1]:
                self._skip_stack.append(tag)  # nested element of the same name
            return
        if tag in _SKIP_TAGS or any(name == "hidden" for name, _ in attrs):
            self._skip_stack.append(tag)
            return
        if tag in _HEADINGS:
            self.parts.append("\n\n" + "#" * _HEADINGS[tag] + " ")
        elif tag == "li":
            self.parts.append("\n- ")
        elif tag in ("td", "th"):
            self.parts.append(" | ")
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n\n")
        if tag == "pre":
            self._pre_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
            return
        if self._skip_stack:
            if tag == self._skip_stack[-1]:
                self._skip_stack.pop()
            return
        if tag == "pre":
            self._pre_depth = max(0, self._pre_depth - 1)
        if tag in _HEADINGS or tag in _BLOCK_TAGS:
            self.parts.append("\n\n")

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data)
            return
        if self._skip_stack:
            return
        self.parts.append(data if self._pre_depth else _SPACES.sub(" ", data.replace("\n", " ")))


def _charset(raw: bytes, content_type: str | None) -> str:
    """Charset from the Content-Type header, else a ``<meta charset>`` near the top, else UTF-8."""
    for source in ((content_type or "").encode("latin-1", "ignore"), raw[:2048]):
        match = _CHARSET.search(source)
        if match:
            name = match.group(1).decode("ascii", "ignore")
            try:
                "".encode(name)
            except LookupError:
                continue
            return name
    return "utf-8"


def _tidy(text: str) -> str:
    lines = [_SPACES.sub(" ", line).strip() for line in text.split("\n")]
    joined = "\n".join(lines)
    return _MANY_NEWLINES.sub("\n\n", joined).strip()


def is_html(content_type: str | None) -> bool:
    """True for HTML/XHTML media types (parameters ignored)."""
    media = (content_type or "").split(";", 1)[0].strip().lower()
    return media in _HTML_TYPES


def extract_text(html: bytes, content_type: str | None) -> ExtractedPage:
    """Readable text (and ``<title>``) of an HTML page; other text types are decoded as-is."""
    decoded = html.decode(_charset(html, content_type), errors="replace")
    if content_type is not None and not is_html(content_type):
        return ExtractedPage(title=None, text=_tidy(decoded))
    parser = _TextExtractor()
    parser.feed(decoded)
    parser.close()
    title = _SPACES.sub(" ", "".join(parser.title_parts)).strip()[:MAX_TITLE_CHARS] or None
    return ExtractedPage(title=title, text=_tidy("".join(parser.parts)))
