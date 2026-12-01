"""SSRF-safe website fetcher for web sources (page, sitemap and same-path crawl).

Every request, including each redirect hop and robots.txt, goes through
:func:`app.core.net_guard.validate_url`: http/https only, ports 80/443 only, public addresses
only. In production the connection is pinned to the validated IP (Host header and TLS SNI keep
the original hostname) so DNS rebinding between check and connect cannot reach an internal
address. Redirects are followed manually (max ``web_fetch_max_redirects``). Bodies are capped
on *decoded* bytes (gzip bombs), content types are allow-listed, requests are paced, and
robots.txt is honoured. Pass ``transport`` (tests) to skip real networking and pinning;
validation still runs.
"""

import asyncio
import contextlib
import time
from collections import deque
from collections.abc import AsyncIterator
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Literal
from urllib import robotparser
from urllib.parse import urldefrag, urljoin, urlsplit, urlunsplit
from xml.etree import ElementTree

import httpx

from app.core.config import Settings
from app.core.net_guard import Resolver, UrlNotAllowedError, ValidatedUrl, validate_url

SourceKind = Literal["page", "sitemap", "crawl"]

_HTML_TYPES = frozenset({"text/html", "application/xhtml+xml", "text/plain", "text/markdown"})
_PAGE_TYPES = _HTML_TYPES | {"application/pdf"}
_XML_TYPES = frozenset({"application/xml", "text/xml", "text/plain"})
_ROBOTS_TYPES = frozenset({"text/plain", "text/html", "application/octet-stream"})
_ALLOWED_PORTS = frozenset({80, 443})
_REDIRECTS = frozenset({301, 302, 303, 307, 308})
_MAX_SITEMAP_CHILDREN = 5
_ROBOTS_AGENT = "RAGForgeBot"
_TITLE_SCAN_BYTES = 65_536


@dataclass(frozen=True)
class WebFetchError:
    """Why a URL could not be fetched. ``code`` is client-safe."""

    code: str
    message: str


class _FetchError(Exception):
    def __init__(self, code: str, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.error = WebFetchError(code, message)
        self.status = status


@dataclass(frozen=True)
class FetchedPage:
    """A fetched document."""

    final_url: str
    status: int
    content_type: str
    body: bytes
    title: str | None


@dataclass(frozen=True)
class PageResult:
    """One item produced by :func:`iter_pages`; exactly one of ``page``/``error`` is set."""

    url: str
    page: FetchedPage | None
    error: WebFetchError | None


class _TitleAndLinks(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title: str | None = None
        self.links: list[str] = []
        self._in_title = False
        self._title_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "title" and self.title is None:
            self._in_title = True
        elif tag == "a":
            for name, value in attrs:
                if name == "href" and value:
                    self.links.append(value)

    def handle_endtag(self, tag: str) -> None:
        if tag == "title" and self._in_title:
            self._in_title = False
            self.title = " ".join("".join(self._title_parts).split()) or None

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self._title_parts.append(data)


def _parse_html(body: bytes, *, limit: int | None) -> _TitleAndLinks:
    parser = _TitleAndLinks()
    text = (body if limit is None else body[:limit]).decode("utf-8", errors="replace")
    with contextlib.suppress(Exception):  # malformed markup must never break a sync
        parser.feed(text)
        parser.close()
    return parser


def pinned_request(validated: ValidatedUrl, url: str) -> tuple[str, dict[str, str], dict[str, str]]:
    """Rewrite ``url`` to its first validated IP; returns (url, extra headers, extensions)."""
    parts = urlsplit(url)
    address = validated.addresses[0]
    netloc_host = f"[{address}]" if ":" in address else address
    default_port = 443 if validated.scheme == "https" else 80
    netloc = netloc_host if validated.port == default_port else f"{netloc_host}:{validated.port}"
    host_header = (
        validated.host if validated.port == default_port else f"{validated.host}:{validated.port}"
    )
    pinned = urlunsplit((parts.scheme, netloc, parts.path or "/", parts.query, ""))
    return pinned, {"Host": host_header}, {"sni_hostname": validated.host}


class _Fetcher:
    """One fetching session: shared client, pacing and robots cache."""

    def __init__(
        self,
        settings: Settings,
        client: httpx.AsyncClient,
        *,
        pin: bool,
        resolver: Resolver | None,
    ) -> None:
        self._settings = settings
        self._client = client
        self._pin = pin
        self._resolver = resolver
        self._last_request = 0.0
        self._robots: dict[str, robotparser.RobotFileParser | None] = {}

    async def _pace(self) -> None:
        wait = self._last_request + self._settings.web_fetch_min_interval_seconds - time.monotonic()
        if wait > 0:
            await asyncio.sleep(wait)
        self._last_request = time.monotonic()

    async def _validate(self, url: str) -> ValidatedUrl:
        try:
            return await validate_url(url, allowed_ports=_ALLOWED_PORTS, resolver=self._resolver)
        except UrlNotAllowedError as exc:
            raise _FetchError("url_not_allowed", exc.message) from None

    async def _get(self, url: str, allowed_types: frozenset[str]) -> FetchedPage:
        """GET with manual redirects; raises _FetchError."""
        settings = self._settings
        current = url
        for _hop in range(settings.web_fetch_max_redirects + 1):
            validated = await self._validate(current)
            await self._pace()
            request_url = current
            headers: dict[str, str] = {}
            extensions: dict[str, str] = {}
            if self._pin and validated.addresses:
                request_url, headers, extensions = pinned_request(validated, current)
            headers = {
                **headers,
                "User-Agent": settings.web_fetch_user_agent,
                "Accept": "text/html,text/plain,application/xml,application/pdf;q=0.8,*/*;q=0.1",
            }
            try:
                async with self._client.stream(
                    "GET", request_url, headers=headers, extensions=extensions
                ) as response:
                    if response.status_code in _REDIRECTS:
                        location = response.headers.get("location")
                        if not location:
                            raise _FetchError("http_error", "Redirect without a location")
                        current = urldefrag(urljoin(current, location))[0]
                        continue
                    if response.status_code >= 400:
                        raise _FetchError(
                            "http_error",
                            f"The server answered {response.status_code}",
                            response.status_code,
                        )
                    content_type = (
                        response.headers.get("content-type", "").split(";")[0].strip().lower()
                    )
                    if content_type not in allowed_types:
                        raise _FetchError(
                            "bad_content_type",
                            f"Unsupported content type '{content_type or 'unknown'}'",
                        )
                    declared = response.headers.get("content-length", "")
                    if declared.isdigit() and int(declared) > settings.web_fetch_max_bytes:
                        raise _FetchError("too_large", "The page is too large")
                    body = bytearray()
                    async for chunk in response.aiter_bytes():
                        body.extend(chunk)
                        if len(body) > settings.web_fetch_max_bytes:
                            raise _FetchError("too_large", "The page is too large")
                    parsed = (
                        _parse_html(bytes(body), limit=_TITLE_SCAN_BYTES)
                        if content_type in _HTML_TYPES
                        else None
                    )
                    return FetchedPage(
                        final_url=current,
                        status=response.status_code,
                        content_type=content_type,
                        body=bytes(body),
                        title=parsed.title if parsed else None,
                    )
            except httpx.TimeoutException:
                raise _FetchError("timeout", "The request timed out") from None
            except httpx.HTTPError:
                raise _FetchError("http_error", "The request failed") from None
        raise _FetchError("too_many_redirects", "Too many redirects")

    async def _robots_for(self, url: str) -> robotparser.RobotFileParser | None:
        """Parsed robots.txt for the URL's origin; ``None`` means 'everything allowed'."""
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin in self._robots:
            return self._robots[origin]
        parser: robotparser.RobotFileParser | None
        try:
            page = await self._get(f"{origin}/robots.txt", _ROBOTS_TYPES)
            parser = robotparser.RobotFileParser()
            parser.parse(page.body.decode("utf-8", errors="replace").splitlines())
        except _FetchError as failure:
            if failure.status is not None and 400 <= failure.status < 500:
                parser = None  # no robots.txt: allowed (RFC 9309)
            else:
                # unreachable / 5xx / unsafe redirect: assume disallowed (RFC 9309)
                parser = robotparser.RobotFileParser()
                parser.parse(["User-agent: *", "Disallow: /"])
        self._robots[origin] = parser
        return parser

    async def fetch(self, url: str, allowed_types: frozenset[str]) -> FetchedPage:
        """Robots-checked fetch; raises _FetchError."""
        await self._validate(url)  # fail fast (and uniformly) before any robots request
        robots = await self._robots_for(url)
        if robots is not None and not robots.can_fetch(_ROBOTS_AGENT, url):
            raise _FetchError("robots_disallowed", "robots.txt does not allow fetching this page")
        return await self._get(url, allowed_types)


def _same_host(a: str, b: str) -> bool:
    return (urlsplit(a).hostname or "").lower() == (urlsplit(b).hostname or "").lower()


def _normalize_link(base: str, href: str) -> str | None:
    absolute = urldefrag(urljoin(base, href.strip()))[0]
    parts = urlsplit(absolute)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None
    return absolute


def _crawl_prefix(start_url: str) -> str:
    path = urlsplit(start_url).path or "/"
    if not path.endswith("/") and "." in path.rsplit("/", 1)[-1]:
        path = path.rsplit("/", 1)[0] + "/"
    return path.rstrip("/")


def _within_prefix(url: str, prefix: str) -> bool:
    path = (urlsplit(url).path or "/").rstrip("/")
    return prefix == "" or path == prefix or path.startswith(prefix + "/")


def _parse_sitemap(body: bytes) -> tuple[list[str], list[str]]:
    """Return (page urls, child sitemap urls). Rejects DTD/entity declarations."""
    lowered = body[:4096].lower()
    if b"<!doctype" in lowered or b"<!entity" in body.lower():
        raise _FetchError("bad_content_type", "Unsafe XML in sitemap")
    try:
        root = ElementTree.fromstring(body)  # noqa: S314 - DTDs rejected above
    except ElementTree.ParseError:
        raise _FetchError("bad_content_type", "The sitemap is not valid XML") from None
    tag = root.tag.rsplit("}", 1)[-1]
    locs = [
        (element.text or "").strip()
        for element in root.iter()
        if element.tag.rsplit("}", 1)[-1] == "loc" and (element.text or "").strip()
    ]
    return ([], locs) if tag == "sitemapindex" else (locs, [])


async def iter_pages(
    start_url: str,
    kind: SourceKind,
    max_pages: int,
    settings: Settings,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
    resolver: Resolver | None = None,
) -> AsyncIterator[PageResult]:
    """Yield fetched pages one at a time. The first item always concerns ``start_url``.

    For ``kind="sitemap"`` the first item is the first listed page (the sitemap itself is not
    yielded); if the sitemap cannot be read, the first item is an error for ``start_url``.
    A failed start URL yields a single error item and stops.
    """
    limit = max(1, min(max_pages, settings.web_source_max_pages))
    client = httpx.AsyncClient(
        transport=transport,
        timeout=settings.web_fetch_timeout_seconds,
        follow_redirects=False,
        trust_env=False,
    )
    fetcher = _Fetcher(settings, client, pin=transport is None, resolver=resolver)
    try:
        if kind == "sitemap":
            urls_or_error = await _discover_sitemap(fetcher, start_url, limit)
            if isinstance(urls_or_error, WebFetchError):
                yield PageResult(start_url, None, urls_or_error)
                return
            for url in urls_or_error:
                yield await _page_result(fetcher, url)
            return
        first = await _page_result(fetcher, start_url)
        yield first
        if kind != "crawl" or first.page is None:
            return
        async for item in _crawl(fetcher, start_url, first, limit, settings):
            yield item
    finally:
        await client.aclose()


async def _page_result(fetcher: _Fetcher, url: str) -> PageResult:
    try:
        return PageResult(url, await fetcher.fetch(url, _PAGE_TYPES), None)
    except _FetchError as failure:
        return PageResult(url, None, failure.error)


async def _discover_sitemap(
    fetcher: _Fetcher, start_url: str, limit: int
) -> list[str] | WebFetchError:
    try:
        page = await fetcher.fetch(start_url, _XML_TYPES)
        pages, children = _parse_sitemap(page.body)
        for child in children[:_MAX_SITEMAP_CHILDREN]:  # index depth 1: children must be urlsets
            if len(pages) >= limit:
                break
            child_page = await fetcher.fetch(child, _XML_TYPES)
            child_pages, _nested = _parse_sitemap(child_page.body)
            pages.extend(child_pages)
    except _FetchError as failure:
        return failure.error
    seen: set[str] = set()
    urls: list[str] = []
    for raw in pages:
        url = _normalize_link(start_url, raw)
        if url and _same_host(url, start_url) and url not in seen:
            seen.add(url)
            urls.append(url)
        if len(urls) >= limit:
            break
    if not urls:
        return WebFetchError("http_error", "The sitemap lists no pages on this site")
    return urls


async def _crawl(
    fetcher: _Fetcher, start_url: str, first: PageResult, limit: int, settings: Settings
) -> AsyncIterator[PageResult]:
    prefix = _crawl_prefix(start_url)
    seen = {urldefrag(start_url)[0]}
    queue: deque[tuple[str, int]] = deque()
    produced = 1

    def enqueue(item: PageResult, depth: int) -> None:
        page = item.page
        if (
            page is None
            or page.content_type not in _HTML_TYPES
            or depth >= settings.web_source_crawl_depth
        ):
            return
        for href in _parse_html(page.body, limit=None).links:
            link = _normalize_link(page.final_url, href)
            if (
                link
                and link not in seen
                and _same_host(link, start_url)
                and _within_prefix(link, prefix)
            ):
                seen.add(link)
                queue.append((link, depth + 1))

    enqueue(first, 0)
    while queue and produced < limit:
        url, depth = queue.popleft()
        item = await _page_result(fetcher, url)
        produced += 1
        yield item
        enqueue(item, depth)
