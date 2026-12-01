"""Hardened web fetcher: SSRF per hop, caps, robots, sitemap and crawl (no network)."""

import gzip
from collections.abc import Callable

import httpx
import pytest

from app.core.config import Settings
from app.core.net_guard import ValidatedUrl
from app.ingestion import web_fetch
from app.ingestion.web_fetch import PageResult, iter_pages, pinned_request

PUBLIC = "93.184.216.34"
HTML = {"content-type": "text/html; charset=utf-8"}
XML = {"content-type": "application/xml"}


@pytest.fixture
def cfg(settings: Settings) -> Settings:
    return settings.model_copy(update={"web_fetch_min_interval_seconds": 0.0})


async def _resolver(host: str, _port: int) -> list[str]:
    return ["10.0.0.7"] if host.startswith("internal") else [PUBLIC]


Handler = Callable[[httpx.Request], httpx.Response]


async def collect(
    handler: Handler,
    url: str,
    kind: str = "page",
    max_pages: int = 10,
    settings: Settings | None = None,
) -> list[PageResult]:
    assert settings is not None
    transport = httpx.MockTransport(handler)
    return [
        item
        async for item in iter_pages(
            url,
            kind,  # type: ignore[arg-type]
            max_pages,
            settings,
            transport=transport,
            resolver=_resolver,
        )
    ]


def site(pages: dict[str, tuple[int, dict[str, str], bytes | str]]) -> Handler:
    def handler(request: httpx.Request) -> httpx.Response:
        key = request.url.path + (f"?{request.url.query.decode()}" if request.url.query else "")
        status, headers, body = pages.get(key, (404, {}, b"missing"))
        return httpx.Response(status, headers=headers, content=body)

    return handler


async def test_page_returns_body_and_title(cfg: Settings) -> None:
    handler = site({"/a": (200, HTML, "<html><title> Hello  World </title><body>x</body></html>")})
    items = await collect(handler, "https://docs.example.com/a", settings=cfg)
    assert len(items) == 1
    assert items[0].url == "https://docs.example.com/a"
    assert items[0].error is None
    assert items[0].page is not None
    assert items[0].page.title == "Hello World"
    assert items[0].page.status == 200
    assert items[0].page.content_type == "text/html"
    assert b"<body>x</body>" in items[0].page.body


async def test_user_agent_and_ports(cfg: Settings) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, headers=HTML, content="<title>t</title>")

    await collect(handler, "https://docs.example.com/a", settings=cfg)
    assert all(r.headers["user-agent"].startswith("RAGForgeBot/0.5 (+https://") for r in seen)
    assert all("authorization" not in r.headers and "cookie" not in r.headers for r in seen)
    items = await collect(handler, "http://docs.example.com:8080/a", settings=cfg)
    assert items[0].error is not None
    assert items[0].error.code == "url_not_allowed"


@pytest.mark.parametrize(
    "start",
    [
        "http://127.0.0.1/",
        "http://169.254.169.254/",
        "http://internal.example.com/",
        "ftp://x.com/",
    ],
)
async def test_start_url_must_be_public(start: str, cfg: Settings) -> None:
    items = await collect(site({}), start, settings=cfg)
    assert len(items) == 1
    assert items[0].page is None
    assert items[0].error is not None
    assert items[0].error.code == "url_not_allowed"


async def test_redirect_to_private_target_is_refused_per_hop(cfg: Settings) -> None:
    hits: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        hits.append(str(request.url))
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(302, headers={"location": "http://169.254.169.254/latest/"})

    items = await collect(handler, "https://docs.example.com/a", settings=cfg)
    assert items[0].error is not None
    assert items[0].error.code == "url_not_allowed"
    assert not any("169.254" in h for h in hits), "the internal URL must never be requested"


async def test_redirect_to_dns_private_host_is_refused(cfg: Settings) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(301, headers={"location": "https://internal.corp/x"})

    items = await collect(handler, "https://docs.example.com/a", settings=cfg)
    assert items[0].error is not None
    assert items[0].error.code == "url_not_allowed"


async def test_safe_redirect_is_followed_and_final_url_reported(cfg: Settings) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.path == "/old":
            return httpx.Response(301, headers={"location": "/new#frag"})
        return httpx.Response(200, headers=HTML, content="<title>New</title>")

    items = await collect(handler, "https://docs.example.com/old", settings=cfg)
    assert items[0].page is not None
    assert items[0].page.final_url == "https://docs.example.com/new"


async def test_too_many_redirects(cfg: Settings) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(302, headers={"location": "/loop"})

    items = await collect(handler, "https://docs.example.com/loop", settings=cfg)
    assert items[0].error is not None
    assert items[0].error.code == "too_many_redirects"


async def test_size_caps_apply_to_declared_streamed_and_decoded_bytes(cfg: Settings) -> None:
    small = cfg.model_copy(update={"web_fetch_max_bytes": 2048})
    robots = httpx.Response(404)

    def declared(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return robots
        return httpx.Response(200, headers={**HTML, "content-length": "999999"}, content=b"x")

    def streamed(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return robots
        return httpx.Response(200, headers=HTML, content=b"a" * 5000)

    def bomb(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return robots
        packed = gzip.compress(b"a" * 1_000_000)
        assert len(packed) < 2048  # tiny on the wire, huge once decoded
        return httpx.Response(200, headers={**HTML, "content-encoding": "gzip"}, content=packed)

    for handler in (declared, streamed, bomb):
        items = await collect(handler, "https://docs.example.com/a", settings=small)
        assert items[0].error is not None, handler
        assert items[0].error.code == "too_large", handler


async def test_content_type_allow_list_http_error_and_timeout(cfg: Settings) -> None:
    pages = {
        "/img": (200, {"content-type": "image/png"}, b"\x89PNG"),
        "/pdf": (200, {"content-type": "application/pdf"}, b"%PDF-1.4"),
        "/gone": (404, HTML, "nope"),
    }
    assert (await collect(site(pages), "https://d.example.com/img", settings=cfg))[
        0
    ].error.code == "bad_content_type"  # type: ignore[union-attr]
    pdf = await collect(site(pages), "https://d.example.com/pdf", settings=cfg)
    assert pdf[0].page is not None
    assert pdf[0].page.content_type == "application/pdf"
    gone = await collect(site(pages), "https://d.example.com/gone", settings=cfg)
    assert gone[0].error is not None
    assert gone[0].error.code == "http_error"

    def slow(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        raise httpx.ReadTimeout("slow", request=request)

    timed = await collect(slow, "https://d.example.com/a", settings=cfg)
    assert timed[0].error is not None
    assert timed[0].error.code == "timeout"


async def test_robots_disallow_allow_and_unreachable(cfg: Settings) -> None:
    def make(robots: httpx.Response) -> Handler:
        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/robots.txt":
                return robots
            return httpx.Response(200, headers=HTML, content="<title>ok</title>")

        return handler

    deny = httpx.Response(
        200, headers={"content-type": "text/plain"}, content="User-agent: *\nDisallow: /private\n"
    )
    blocked = await collect(make(deny), "https://d.example.com/private/x", settings=cfg)
    assert blocked[0].error is not None
    assert blocked[0].error.code == "robots_disallowed"
    allowed = await collect(make(deny), "https://d.example.com/public", settings=cfg)
    assert allowed[0].page is not None
    ours = httpx.Response(
        200,
        headers={"content-type": "text/plain"},
        content="User-agent: RAGForgeBot\nDisallow: /\n",
    )
    blocked_us = await collect(make(ours), "https://d.example.com/public", settings=cfg)
    assert blocked_us[0].error is not None
    assert blocked_us[0].error.code == "robots_disallowed"
    # 404 robots.txt: everything allowed. 5xx: assume disallowed (RFC 9309).
    assert (await collect(make(httpx.Response(404)), "https://d.example.com/p", settings=cfg))[
        0
    ].page
    down = await collect(make(httpx.Response(503)), "https://d.example.com/p", settings=cfg)
    assert down[0].error is not None
    assert down[0].error.code == "robots_disallowed"


def _urlset(*urls: str) -> str:
    body = "".join(f"<url><loc>{u}</loc></url>" for u in urls)
    return f'<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}</urlset>'


async def test_sitemap_urlset_index_host_filter_and_cap(cfg: Settings) -> None:
    pages = {
        "/robots.txt": (404, {}, b""),
        "/sitemap.xml": (
            200,
            XML,
            _urlset(
                "https://d.example.com/a",
                "https://d.example.com/b",
                "https://evil.example.net/c",  # other host: dropped
                "https://d.example.com/a",  # duplicate: dropped
                "https://d.example.com/d",
            ),
        ),
        "/a": (200, HTML, "<title>A</title>"),
        "/b": (200, HTML, "<title>B</title>"),
        "/d": (200, HTML, "<title>D</title>"),
    }
    items = await collect(site(pages), "https://d.example.com/sitemap.xml", "sitemap", 2, cfg)
    assert [i.url for i in items] == ["https://d.example.com/a", "https://d.example.com/b"]
    assert [i.page.title for i in items if i.page] == ["A", "B"]

    index = (
        '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        "<sitemap><loc>https://d.example.com/s1.xml</loc></sitemap></sitemapindex>"
    )
    pages.update(
        {
            "/sitemap.xml": (200, XML, index),
            "/s1.xml": (200, XML, _urlset("https://d.example.com/a")),
        }
    )
    items = await collect(site(pages), "https://d.example.com/sitemap.xml", "sitemap", 5, cfg)
    assert [i.url for i in items] == ["https://d.example.com/a"]


async def test_sitemap_failures_report_error_for_start_url(cfg: Settings) -> None:
    bomb = (
        '<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY a "aaaa">]>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>&a;</loc></url></urlset>'
    )
    pages = {
        "/robots.txt": (404, {}, b""),
        "/s.xml": (200, XML, bomb),
        "/bad.xml": (200, XML, "<x"),
    }
    for path in ("/s.xml", "/bad.xml", "/none.xml"):
        items = await collect(site(pages), f"https://d.example.com{path}", "sitemap", 5, cfg)
        assert len(items) == 1
        assert items[0].page is None
        assert items[0].error is not None
        assert items[0].url == f"https://d.example.com{path}"


async def test_crawl_stays_in_host_and_path_prefix_and_depth(cfg: Settings) -> None:
    def page(*links: str) -> tuple[int, dict[str, str], str]:
        anchors = "".join(f'<a href="{href}">x</a>' for href in links)
        return 200, HTML, f"<title>t</title>{anchors}"

    pages = {
        "/robots.txt": (404, {}, b""),
        "/docs/": page(
            "/docs/a", "/docs/b#frag", "/blog/x", "https://other.example.com/docs/z", "mailto:a@b.c"
        ),
        "/docs/a": page("/docs/a/deep", "/docs/"),
        "/docs/b": page(),
        "/docs/a/deep": page("/docs/a/deeper"),
        "/docs/a/deeper": page(),
        "/blog/x": page(),
    }
    items = await collect(site(pages), "https://d.example.com/docs/", "crawl", 20, cfg)
    urls = [i.url for i in items]
    assert urls[0] == "https://d.example.com/docs/"
    assert set(urls) == {
        "https://d.example.com/docs/",
        "https://d.example.com/docs/a",
        "https://d.example.com/docs/b",
        "https://d.example.com/docs/a/deep",  # depth 2 reached
    }  # /docs/a/deeper would be depth 3; /blog and other hosts never
    capped = await collect(site(pages), "https://d.example.com/docs/", "crawl", 2, cfg)
    assert len(capped) == 2


async def test_max_pages_is_capped_server_side(cfg: Settings) -> None:
    tight = cfg.model_copy(update={"web_source_max_pages": 2})
    urls = [f"https://d.example.com/p{i}" for i in range(6)]
    pages: dict[str, tuple[int, dict[str, str], bytes | str]] = {
        "/robots.txt": (404, {}, b""),
        "/s.xml": (200, XML, _urlset(*urls)),
    }
    pages.update({f"/p{i}": (200, HTML, "<title>t</title>") for i in range(6)})
    items = await collect(site(pages), "https://d.example.com/s.xml", "sitemap", 1000, tight)
    assert len(items) == 2


async def test_pacing_waits_between_requests(
    cfg: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    sleeps: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    monkeypatch.setattr(web_fetch.asyncio, "sleep", fake_sleep)
    paced = cfg.model_copy(update={"web_fetch_min_interval_seconds": 5.0})
    await collect(
        site({"/robots.txt": (404, {}, b""), "/a": (200, HTML, "<title>a</title>")}),
        "https://d.example.com/a",
        settings=paced,
    )
    assert sleeps
    assert all(0 < s <= 5.0 for s in sleeps)


def test_pinned_request_connects_to_validated_ip_but_keeps_host_and_sni() -> None:
    validated = ValidatedUrl("https", "docs.example.com", 443, (PUBLIC,))
    url, headers, extensions = pinned_request(validated, "https://docs.example.com/a/b?q=1#f")
    assert url == f"https://{PUBLIC}/a/b?q=1"
    assert headers == {"Host": "docs.example.com"}
    assert extensions == {"sni_hostname": "docs.example.com"}
    v6 = ValidatedUrl("http", "x.example.com", 80, ("2606:2800::1",))
    assert pinned_request(v6, "http://x.example.com/")[0] == "http://[2606:2800::1]/"
