"""Knowledge base / document / chunk / search / provider API tests (incl. tenant isolation)."""

from pathlib import Path

import httpx
import pytest

from app.core.config import Settings
from tests.conftest import DrainJobs, RegisterUser
from tests.ingestion.documents import make_pdf
from tests.knowledge_bases.helpers import API, create_kb, create_project, kb_url, upload, upload_ok

pytestmark = pytest.mark.integration

REFUND_TEXT = (
    "Refund policy: customers can request a refund within 30 days of purchase.\n\n"
    "Shipping policy: orders ship within two business days to most regions.\n\n"
    "Warranty: hardware is covered for one year against manufacturing defects."
)


def _stored_files(settings: Settings) -> set[Path]:
    root = Path(settings.storage_root)
    return {p for p in root.rglob("*") if p.is_file()} if root.exists() else set()


async def test_kb_crud_with_defaults_and_counts(
    client: httpx.AsyncClient, auth_headers: dict[str, str], settings: Settings
) -> None:
    project_id = await create_project(client, auth_headers)
    kb = await create_kb(client, auth_headers, project_id, name="Docs", description="d")
    assert kb["embedding_provider"] == "local-hash"
    assert kb["embedding_dimension"] == settings.local_hash_embedding_dimension
    assert (kb["chunk_size"], kb["chunk_overlap"]) == (
        settings.default_chunk_size,
        settings.default_chunk_overlap,
    )
    assert (kb["document_count"], kb["chunk_count"]) == (0, 0)

    listed = await client.get(f"{API}/projects/{project_id}/knowledge-bases", headers=auth_headers)
    assert [item["id"] for item in listed.json()["items"]] == [kb["id"]]

    patched = await client.patch(
        kb_url(project_id, kb["id"]), json={"name": "Renamed"}, headers=auth_headers
    )
    assert patched.status_code == 200
    assert patched.json()["name"] == "Renamed"
    assert patched.json()["description"] == "d"

    rejected = await client.patch(
        kb_url(project_id, kb["id"]), json={"chunk_size": 500}, headers=auth_headers
    )
    assert rejected.status_code == 422

    deleted = await client.delete(kb_url(project_id, kb["id"]), headers=auth_headers)
    assert deleted.status_code == 204
    missing = await client.get(kb_url(project_id, kb["id"]), headers=auth_headers)
    assert missing.status_code == 404


@pytest.mark.parametrize(
    ("body", "status", "code"),
    [
        ({"chunk_size": 200, "chunk_overlap": 200}, 422, "validation_failed"),
        ({"chunk_size": 50}, 422, "request_validation_failed"),
        ({"embedding_provider": "nope"}, 422, "validation_failed"),
        ({"embedding_provider": "openai"}, 422, "provider_not_configured"),
        ({"name": ""}, 422, "request_validation_failed"),
    ],
)
async def test_kb_create_validation(
    client: httpx.AsyncClient, auth_headers: dict[str, str], body: dict, status: int, code: str
) -> None:
    project_id = await create_project(client, auth_headers)
    response = await client.post(
        f"{API}/projects/{project_id}/knowledge-bases",
        json={"name": "kb", **body},
        headers=auth_headers,
    )
    assert response.status_code == status, response.text
    assert response.json()["error"]["code"] == code


async def test_upload_ingest_inspect_search_flow(
    client: httpx.AsyncClient, auth_headers: dict[str, str], drain_jobs: DrainJobs
) -> None:
    project_id = await create_project(client, auth_headers)
    kb = await create_kb(client, auth_headers, project_id, chunk_size=120, chunk_overlap=20)
    url = kb_url(project_id, kb["id"])
    document = await upload_ok(
        client, auth_headers, project_id, kb["id"], "policies.txt", REFUND_TEXT.encode()
    )
    assert document["status"] == "queued"
    assert document["content_type"] == "text/plain"
    assert document["size_bytes"] == len(REFUND_TEXT.encode())

    assert await drain_jobs() >= 1

    fetched = (await client.get(f"{url}/documents/{document['id']}", headers=auth_headers)).json()
    assert fetched["status"] == "indexed", fetched
    assert fetched["chunk_count"] >= 3
    assert fetched["metadata"]["format"] == "text"
    assert fetched["indexed_at"] is not None

    listed = (await client.get(f"{url}/documents", headers=auth_headers)).json()["items"]
    assert [item["id"] for item in listed] == [document["id"]]

    chunks = (
        await client.get(f"{url}/documents/{document['id']}/chunks", headers=auth_headers)
    ).json()["items"]
    assert [chunk["chunk_index"] for chunk in chunks] == list(range(len(chunks)))
    assert all("embedding" not in chunk for chunk in chunks)
    assert REFUND_TEXT[chunks[0]["char_start"] : chunks[0]["char_end"]] == chunks[0]["content"]

    kb_after = (await client.get(url, headers=auth_headers)).json()
    assert (kb_after["document_count"], kb_after["chunk_count"]) == (1, len(chunks))

    search = await client.post(
        f"{url}/search", json={"query": "How do I get a refund?", "top_k": 2}, headers=auth_headers
    )
    assert search.status_code == 200, search.text
    result = search.json()
    assert result["top_k"] == 2
    assert len(result["chunks"]) <= 2
    assert "refund" in result["chunks"][0]["content"].lower()
    assert result["chunks"][0]["document_name"] == "policies.txt"
    scores = [chunk["score"] for chunk in result["chunks"]]
    assert scores == sorted(scores, reverse=True)

    strict = await client.post(
        f"{url}/search", json={"query": "refund", "score_threshold": 0.99}, headers=auth_headers
    )
    assert strict.json()["chunks"] == []
    filtered = await client.post(
        f"{url}/search",
        json={"query": "refund", "metadata_filter": {"format": "pdf"}},
        headers=auth_headers,
    )
    assert filtered.json()["chunks"] == []


@pytest.mark.parametrize(
    "body",
    [
        {"query": ""},
        {"query": "   "},
        {"query": "q", "top_k": 0},
        {"query": "q", "score_threshold": 2},
    ],
)
async def test_search_validation(
    client: httpx.AsyncClient, auth_headers: dict[str, str], body: dict
) -> None:
    project_id = await create_project(client, auth_headers)
    kb = await create_kb(client, auth_headers, project_id)
    response = await client.post(
        f"{kb_url(project_id, kb['id'])}/search", json=body, headers=auth_headers
    )
    assert response.status_code == 422


async def test_pdf_chunks_carry_page_metadata(
    client: httpx.AsyncClient, auth_headers: dict[str, str], drain_jobs: DrainJobs
) -> None:
    project_id = await create_project(client, auth_headers)
    kb = await create_kb(client, auth_headers, project_id, chunk_size=100, chunk_overlap=0)
    pdf = make_pdf(
        [
            ["The first page talks about apples and orchards in autumn."],
            ["The second page talks about pears and their ripening season."],
        ]
    )
    document = await upload_ok(client, auth_headers, project_id, kb["id"], "fruit.pdf", pdf)
    await drain_jobs()
    url = kb_url(project_id, kb["id"])
    chunks = (
        await client.get(f"{url}/documents/{document['id']}/chunks", headers=auth_headers)
    ).json()["items"]
    assert [chunk["metadata"]["page_start"] for chunk in chunks] == [1, 2]
    result = (
        await client.post(
            f"{url}/search",
            json={"query": "apples", "score_threshold": -1, "metadata_filter": {"page_start": 2}},
            headers=auth_headers,
        )
    ).json()
    assert [chunk["metadata"]["page_start"] for chunk in result["chunks"]] == [2]
    assert "pears" in result["chunks"][0]["content"]


async def test_reindex_rules_and_delete(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    drain_jobs: DrainJobs,
    settings: Settings,
) -> None:
    project_id = await create_project(client, auth_headers)
    kb = await create_kb(client, auth_headers, project_id)
    url = kb_url(project_id, kb["id"])
    files_before = _stored_files(settings)
    document = await upload_ok(
        client, auth_headers, project_id, kb["id"], "a.md", b"# A\n\nBody text."
    )
    assert len(_stored_files(settings) - files_before) == 1

    queued = await client.post(f"{url}/documents/{document['id']}/reindex", headers=auth_headers)
    assert queued.status_code == 409
    assert queued.json()["error"]["code"] == "conflict"

    await drain_jobs()
    reindexed = await client.post(f"{url}/documents/{document['id']}/reindex", headers=auth_headers)
    assert reindexed.status_code == 202
    assert reindexed.json()["status"] == "queued"
    await drain_jobs()
    again = (await client.get(f"{url}/documents/{document['id']}", headers=auth_headers)).json()
    assert again["status"] == "indexed"

    deleted = await client.delete(f"{url}/documents/{document['id']}", headers=auth_headers)
    assert deleted.status_code == 204
    assert _stored_files(settings) == files_before
    gone = await client.get(f"{url}/documents/{document['id']}/chunks", headers=auth_headers)
    assert gone.status_code == 404
    assert (await client.get(url, headers=auth_headers)).json()["chunk_count"] == 0


async def test_kb_delete_removes_files(
    client: httpx.AsyncClient, auth_headers: dict[str, str], settings: Settings
) -> None:
    project_id = await create_project(client, auth_headers)
    kb = await create_kb(client, auth_headers, project_id)
    files_before = _stored_files(settings)
    for name in ("a.txt", "b.txt"):
        await upload_ok(client, auth_headers, project_id, kb["id"], name, b"content")
    assert len(_stored_files(settings) - files_before) == 2
    assert (
        await client.delete(kb_url(project_id, kb["id"]), headers=auth_headers)
    ).status_code == 204
    assert _stored_files(settings) == files_before


async def test_upload_errors(
    client: httpx.AsyncClient, auth_headers: dict[str, str], settings: Settings
) -> None:
    project_id = await create_project(client, auth_headers)
    kb = await create_kb(client, auth_headers, project_id)
    wrong_type = await upload(client, auth_headers, project_id, kb["id"], "x.exe", b"MZ")
    assert wrong_type.status_code == 415
    spoofed = await upload(client, auth_headers, project_id, kb["id"], "x.pdf", b"not pdf")
    assert spoofed.status_code == 415
    missing_field = await client.post(
        f"{kb_url(project_id, kb['id'])}/documents",
        files={"other": ("a.txt", b"x", "text/plain")},
        headers=auth_headers,
    )
    assert missing_field.status_code == 422
    huge = await client.post(
        f"{kb_url(project_id, kb['id'])}/documents",
        content=b"x",
        headers={**auth_headers, "content-length": str(settings.max_upload_bytes * 2)},
    )
    assert huge.status_code == 413


async def test_tenant_isolation(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    register_user: RegisterUser,
    drain_jobs: DrainJobs,
) -> None:
    project_id = await create_project(client, auth_headers)
    kb = await create_kb(client, auth_headers, project_id)
    document = await upload_ok(
        client, auth_headers, project_id, kb["id"], "secret.txt", b"top secret plan"
    )
    await drain_jobs()
    intruder = await register_user(email="mallory@example.com")
    url = kb_url(project_id, kb["id"])
    doc_url = f"{url}/documents/{document['id']}"
    requests = [
        ("GET", f"{API}/projects/{project_id}/knowledge-bases", None),
        ("POST", f"{API}/projects/{project_id}/knowledge-bases", {"name": "x"}),
        ("GET", url, None),
        ("PATCH", url, {"name": "pwned"}),
        ("DELETE", url, None),
        ("GET", f"{url}/documents", None),
        ("GET", doc_url, None),
        ("GET", f"{doc_url}/chunks", None),
        ("POST", f"{doc_url}/reindex", None),
        ("DELETE", doc_url, None),
        ("POST", f"{url}/search", {"query": "secret"}),
    ]
    for method, target, body in requests:
        response = await client.request(method, target, json=body, headers=intruder)
        assert response.status_code == 404, (method, target, response.text)
    upload_attempt = await upload(client, intruder, project_id, kb["id"], "a.txt", b"x")
    assert upload_attempt.status_code == 404

    # The intruder's own project cannot reach the victim's KB either.
    own_project = await create_project(client, intruder)
    cross = await client.get(kb_url(own_project, kb["id"]), headers=intruder)
    assert cross.status_code == 404
    # The owner still sees everything intact.
    assert (await client.get(doc_url, headers=auth_headers)).json()["status"] == "indexed"


async def test_unauthenticated_requests_rejected(client: httpx.AsyncClient) -> None:
    for path in ("/embedding-providers", "/llm-providers"):
        assert (await client.get(f"{API}{path}")).status_code == 401


async def test_provider_catalogs(client: httpx.AsyncClient, auth_headers: dict[str, str]) -> None:
    embeddings = (await client.get(f"{API}/embedding-providers", headers=auth_headers)).json()[
        "items"
    ]
    by_id = {item["id"]: item for item in embeddings}
    assert by_id["local-hash"]["configured"]
    assert by_id["local-hash"]["local_demo"]
    assert by_id["openai"]["configured"] is False
    llms = (await client.get(f"{API}/llm-providers", headers=auth_headers)).json()["items"]
    llm_by_id = {item["id"]: item for item in llms}
    assert llm_by_id["local-extractive"]["configured"]
    assert llm_by_id["anthropic"]["configured"] is False
    assert llm_by_id["anthropic"]["default_model"] in llm_by_id["anthropic"]["models"]
    assert not any("key" in field for item in [*embeddings, *llms] for field in item)


async def test_project_delete_removes_stored_files(
    client: httpx.AsyncClient, auth_headers: dict[str, str], settings: Settings
) -> None:
    project_id = await create_project(client, auth_headers)
    kb = await create_kb(client, auth_headers, project_id)
    await upload_ok(client, auth_headers, project_id, kb["id"], "a.txt", b"Some text body.")
    project_dir = Path(settings.storage_root) / project_id
    assert any(p.is_file() for p in project_dir.rglob("*"))

    deleted = await client.delete(f"{API}/projects/{project_id}", headers=auth_headers)
    assert deleted.status_code == 204
    assert not project_dir.exists()
