"""Website sources: API contract, sync job (add / unchanged / update / remove), isolation."""

from typing import Any

import httpx
import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.db.models import Document, KbSource
from app.ingestion import web_fetch
from app.ingestion.web_fetch import WebFetchError
from app.knowledge_bases import sources_service
from app.knowledge_bases.sources_service import document_title
from tests.api.helpers import API, create_project
from tests.conftest import DrainJobs, RegisterUser
from tests.sources.helpers import FakeSite, create_kb, html_page, install, no_check, sources_url

pytestmark = pytest.mark.integration

START = "https://docs.example.com/guide"


async def _setup(client: httpx.AsyncClient, headers: dict[str, str]) -> tuple[str, str, str]:
    pid = await create_project(client, headers)
    kb = await create_kb(client, headers, pid)
    return pid, kb, sources_url(pid, kb)


async def _documents(
    client: httpx.AsyncClient, headers: dict[str, str], pid: str, kb: str
) -> list[dict[str, Any]]:
    response = await client.get(
        f"{API}/projects/{pid}/knowledge-bases/{kb}/documents", headers=headers
    )
    assert response.status_code == 200
    items: list[dict[str, Any]] = response.json()["items"]
    return items


async def _source(client: httpx.AsyncClient, headers: dict[str, str], url: str) -> dict[str, Any]:
    items = (await client.get(url, headers=headers)).json()["items"]
    assert len(items) == 1
    source: dict[str, Any] = items[0]
    return source


async def test_page_import_and_resync_lifecycle(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    drain_jobs: DrainJobs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    site = FakeSite({START: html_page("Guide", "Pelicans nest on the quiet northern cliffs.")})
    install(monkeypatch, site)
    pid, kb, url = await _setup(client, auth_headers)

    created = await client.post(url, json={"kind": "page", "url": START}, headers=auth_headers)
    assert created.status_code == 202, created.text
    body = created.json()
    assert body["status"] == "syncing"
    assert body["max_pages"] == 10
    assert set(body) == {
        "id",
        "knowledge_base_id",
        "kind",
        "url",
        "max_pages",
        "status",
        "page_count",
        "last_synced_at",
        "last_error",
        "last_report",
        "created_at",
    }
    await drain_jobs()

    source = await _source(client, auth_headers, url)
    assert source["status"] == "idle"
    assert source["page_count"] == 1
    assert source["last_report"] == {
        "added": 1,
        "updated": 0,
        "unchanged": 0,
        "removed": 0,
        "failed": 0,
    }
    assert source["last_synced_at"] is not None
    docs = await _documents(client, auth_headers, pid, kb)
    assert len(docs) == 1
    assert docs[0]["filename"] == "Guide"
    assert docs[0]["status"] == "indexed"
    assert docs[0]["source_id"] == source["id"]
    assert docs[0]["source_url"] == START
    assert docs[0]["content_type"] == "text/markdown"

    search = await client.post(
        f"{API}/projects/{pid}/knowledge-bases/{kb}/search",
        json={"query": "Where do pelicans nest?"},
        headers=auth_headers,
    )
    assert "northern cliffs" in search.json()["chunks"][0]["content"]

    # Unchanged content is skipped.
    resync = await client.post(f"{url}/{source['id']}/sync", headers=auth_headers)
    assert resync.status_code == 202
    assert resync.json()["status"] == "syncing"
    await drain_jobs()
    assert (await _source(client, auth_headers, url))["last_report"]["unchanged"] == 1

    # Changed content replaces the document in place (same id, new chunks).
    site.pages[START] = html_page("Guide v2", "Pelicans now nest on the southern dunes.")
    await client.post(f"{url}/{source['id']}/sync", headers=auth_headers)
    await drain_jobs()
    report = (await _source(client, auth_headers, url))["last_report"]
    assert report["updated"] == 1
    after = await _documents(client, auth_headers, pid, kb)
    assert [d["id"] for d in after] == [docs[0]["id"]]
    assert after[0]["filename"] == "Guide v2"
    chunks = await client.get(
        f"{API}/projects/{pid}/knowledge-bases/{kb}/documents/{docs[0]['id']}/chunks",
        headers=auth_headers,
    )
    assert "southern dunes" in chunks.json()["items"][0]["content"]

    # Delete removes the documents too.
    assert (await client.delete(f"{url}/{source['id']}", headers=auth_headers)).status_code == 204
    assert await _documents(client, auth_headers, pid, kb) == []
    assert (await client.get(url, headers=auth_headers)).json()["items"] == []


async def test_sitemap_sync_removes_vanished_pages_and_keeps_failed_ones(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    drain_jobs: DrainJobs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    a, b, c = (f"https://docs.example.com/{n}" for n in ("a", "b", "c"))
    site = FakeSite(
        {
            a: html_page("A", "Alpha page about otters."),
            b: html_page("B", "Beta page about badgers."),
            c: html_page("C", "Gamma page about cranes."),
        }
    )
    install(monkeypatch, site)
    pid, kb, url = await _setup(client, auth_headers)
    sitemap = "https://docs.example.com/sitemap.xml"
    created = await client.post(
        url, json={"kind": "sitemap", "url": sitemap, "max_pages": 5}, headers=auth_headers
    )
    assert created.status_code == 202
    await drain_jobs()
    assert site.calls[-1] == {"url": sitemap, "kind": "sitemap", "max_pages": 5}
    assert (await _source(client, auth_headers, url))["last_report"]["added"] == 3

    # b fails transiently (kept), c vanished (removed), a unchanged.
    site.pages = {a: site.pages[a], b: WebFetchError("timeout", "Timed out")}
    await client.post(f"{url}/{created.json()['id']}/sync", headers=auth_headers)
    await drain_jobs()
    source = await _source(client, auth_headers, url)
    assert source["last_report"] == {
        "added": 0,
        "updated": 0,
        "unchanged": 1,
        "removed": 1,
        "failed": 1,
    }
    assert source["page_count"] == 2
    names = sorted(d["filename"] for d in await _documents(client, auth_headers, pid, kb))
    assert names == ["A", "B"]


async def test_failed_start_url_marks_source_failed(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    drain_jobs: DrainJobs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install(monkeypatch, FakeSite({}))
    _, _, url = await _setup(client, auth_headers)
    await client.post(url, json={"kind": "page", "url": START}, headers=auth_headers)
    await drain_jobs()
    source = await _source(client, auth_headers, url)
    assert source["status"] == "failed"
    assert source["last_error"] == {"code": "http_error", "message": "HTTP 404"}
    assert source["page_count"] == 0
    # A failed source can be synced again.
    again = await client.post(f"{url}/{source['id']}/sync", headers=auth_headers)
    assert again.status_code == 202


async def test_empty_page_counts_as_failed(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    drain_jobs: DrainJobs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install(monkeypatch, FakeSite({START: b"<html><body><script>x()</script></body></html>"}))
    pid, kb, url = await _setup(client, auth_headers)
    await client.post(url, json={"kind": "page", "url": START}, headers=auth_headers)
    await drain_jobs()
    source = await _source(client, auth_headers, url)
    assert source["status"] == "idle"
    assert source["last_report"]["failed"] == 1
    assert await _documents(client, auth_headers, pid, kb) == []


async def test_validation_and_conflicts(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, _, url = await _setup(client, auth_headers)
    for bad in (
        {"kind": "page", "url": "ftp://example.com/x"},
        {"kind": "page", "url": "not a url"},
        {"kind": "page", "url": "https://user:pw@example.com/"},
        {"kind": "feed", "url": START},
        {"kind": "page", "url": START, "max_pages": 21},
        {"kind": "page", "url": START, "max_pages": 0},
    ):
        response = await client.post(url, json=bad, headers=auth_headers)
        assert response.status_code == 422, bad

    # The real SSRF pre-check rejects private addresses without any DNS lookup.
    private = await client.post(
        url, json={"kind": "page", "url": "http://127.0.0.1/admin"}, headers=auth_headers
    )
    assert private.status_code == 400
    assert private.json()["error"]["code"] == "url_not_allowed"
    metadata = await client.post(
        url, json={"kind": "page", "url": "http://169.254.169.254/latest"}, headers=auth_headers
    )
    assert metadata.json()["error"]["code"] == "url_not_allowed"

    monkeypatch.setattr(sources_service, "check_url_allowed", no_check)
    monkeypatch.setattr(settings, "web_sources_per_kb", 2)
    first = await client.post(url, json={"kind": "page", "url": START}, headers=auth_headers)
    assert first.status_code == 202
    duplicate = await client.post(url, json={"kind": "page", "url": START}, headers=auth_headers)
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "source_exists"
    await client.post(url, json={"kind": "crawl", "url": f"{START}/x"}, headers=auth_headers)
    limit = await client.post(url, json={"kind": "page", "url": f"{START}/y"}, headers=auth_headers)
    assert limit.status_code == 409
    assert limit.json()["error"]["code"] == "source_limit"

    # Still syncing (job not yet run): a second sync is refused.
    busy = await client.post(f"{url}/{first.json()['id']}/sync", headers=auth_headers)
    assert busy.status_code == 409
    assert busy.json()["error"]["code"] == "sync_in_progress"


async def test_one_sync_per_organization_and_stale_syncs(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sources_service, "check_url_allowed", no_check)
    _, _, url = await _setup(client, auth_headers)
    first = (
        await client.post(url, json={"kind": "page", "url": START}, headers=auth_headers)
    ).json()
    second = (
        await client.post(url, json={"kind": "page", "url": f"{START}/2"}, headers=auth_headers)
    ).json()
    async with session_factory() as session:
        await session.execute(
            update(KbSource).where(KbSource.id == second["id"]).values(status="idle")
        )
        await session.commit()
    blocked = await client.post(f"{url}/{second['id']}/sync", headers=auth_headers)
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "sync_in_progress"

    # A sync abandoned long ago (e.g. a restart) no longer blocks anything.
    async with session_factory() as session:
        stale = sources_service.utcnow() - sources_service.STALE_SYNC_AFTER * 2
        await session.execute(
            update(KbSource).where(KbSource.id == first["id"]).values(updated_at=stale)
        )
        await session.commit()
    assert (
        await client.post(f"{url}/{second['id']}/sync", headers=auth_headers)
    ).status_code == 202


async def test_tenant_isolation(
    client: httpx.AsyncClient, register_user: RegisterUser, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sources_service, "check_url_allowed", no_check)
    alice = await register_user(email="alice-src@example.com")
    bob = await register_user(email="bob-src@example.com")
    _, _, url = await _setup(client, alice)
    source = (await client.post(url, json={"kind": "page", "url": START}, headers=alice)).json()
    assert (await client.get(url, headers=bob)).status_code == 404
    assert (
        await client.post(url, json={"kind": "page", "url": START}, headers=bob)
    ).status_code == 404
    assert (await client.post(f"{url}/{source['id']}/sync", headers=bob)).status_code == 404
    assert (await client.delete(f"{url}/{source['id']}", headers=bob)).status_code == 404


async def test_deleted_source_stops_its_sync(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    drain_jobs: DrainJobs,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install(monkeypatch, FakeSite({START: html_page("Guide", "Some text about herons.")}))
    _, _, url = await _setup(client, auth_headers)
    source = (
        await client.post(url, json={"kind": "page", "url": START}, headers=auth_headers)
    ).json()
    assert (await client.delete(f"{url}/{source['id']}", headers=auth_headers)).status_code == 204
    assert await drain_jobs() == 1  # the queued job finds no source and exits quietly
    async with session_factory() as session:
        assert list(await session.scalars(select(Document))) == []


async def test_real_fetcher_through_mock_transport(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    drain_jobs: DrainJobs,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """End to end with C's ``iter_pages`` (robots.txt, content types) on a mocked network."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        return httpx.Response(
            200,
            content=html_page("Kestrels", "Kestrels hover before they dive."),
            headers={"content-type": "text/html; charset=utf-8"},
        )

    async def resolver(host: str, port: int) -> list[str]:
        return ["93.184.216.34"]

    real = web_fetch.iter_pages
    fast = settings.model_copy(update={"web_fetch_min_interval_seconds": 0.0})

    def patched(start_url: str, kind: Any, max_pages: int, _settings: Settings) -> Any:
        return real(
            start_url,
            kind,
            max_pages,
            fast,
            transport=httpx.MockTransport(handler),
            resolver=resolver,
        )

    monkeypatch.setattr(web_fetch, "iter_pages", patched)
    monkeypatch.setattr(sources_service, "check_url_allowed", no_check)
    pid, kb, url = await _setup(client, auth_headers)
    await client.post(url, json={"kind": "page", "url": START}, headers=auth_headers)
    await drain_jobs()
    source = await _source(client, auth_headers, url)
    assert source["status"] == "idle", source
    docs = await _documents(client, auth_headers, pid, kb)
    assert [d["filename"] for d in docs] == ["Kestrels"]


def test_document_title_falls_back_to_url_path() -> None:
    assert document_title(" Hello ", "https://x.example/a") == "Hello"
    assert (
        document_title(None, "https://x.example/docs/intro%20page/") == "x.example/docs/intro page"
    )
    assert document_title("", "https://x.example") == "x.example"
    assert len(document_title("t" * 500, "https://x.example")) == 200
