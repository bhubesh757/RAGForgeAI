"""TEST-ONLY helpers for website sources: a scripted fake site for ``iter_pages``."""

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.ingestion import web_fetch
from app.ingestion.web_fetch import FetchedPage, PageResult, WebFetchError
from tests.api.helpers import API


def html_page(title: str, body: str) -> bytes:
    """A small HTML document."""
    return f"<html><head><title>{title}</title></head><body><p>{body}</p></body></html>".encode()


@dataclass
class FakeSite:
    """Pages keyed by URL; ``iter_pages`` yields them in order (start URL first)."""

    pages: dict[str, bytes | WebFetchError] = field(default_factory=dict)
    calls: list[dict[str, Any]] = field(default_factory=list)

    async def iter_pages(
        self, start_url: str, kind: str, max_pages: int, settings: Any, **_: Any
    ) -> AsyncIterator[PageResult]:
        self.calls.append({"url": start_url, "kind": kind, "max_pages": max_pages})
        if start_url not in self.pages and kind == "page":
            yield PageResult(start_url, None, WebFetchError("http_error", "HTTP 404"))
            return
        urls = [start_url] if kind == "page" else list(self.pages)[:max_pages]
        for url in urls:
            item = self.pages[url]
            if isinstance(item, WebFetchError):
                yield PageResult(url, None, item)
                continue
            title_start = item.find(b"<title>")
            title = (
                item[title_start + 7 : item.find(b"</title>")].decode()
                if title_start >= 0
                else None
            )
            yield PageResult(
                url, FetchedPage(url, 200, "text/html; charset=utf-8", item, title), None
            )


async def no_check(url: str, settings: Any) -> None:
    """Stand-in for the DNS-based SSRF pre-check (tests never touch the network)."""
    del url, settings


def install(monkeypatch: Any, site: FakeSite) -> None:
    """Route the sync job to ``site`` and skip the DNS pre-check."""
    from app.knowledge_bases import sources_service

    monkeypatch.setattr(web_fetch, "iter_pages", site.iter_pages)
    monkeypatch.setattr(sources_service, "check_url_allowed", no_check)


async def create_kb(client: httpx.AsyncClient, headers: dict[str, str], project_id: str) -> str:
    """A local-hash knowledge base."""
    response = await client.post(
        f"{API}/projects/{project_id}/knowledge-bases",
        json={"name": "Docs", "embedding_provider": "local-hash"},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def sources_url(project_id: str, kb_id: str) -> str:
    """Base URL of a KB's sources."""
    return f"{API}/projects/{project_id}/knowledge-bases/{kb_id}/sources"
