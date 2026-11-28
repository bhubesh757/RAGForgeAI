"""API helpers for knowledge base integration tests."""

from typing import Any

import httpx

API = "/api/v1"


async def create_project(
    client: httpx.AsyncClient, headers: dict[str, str], name: str = "p"
) -> str:
    """Create a project and return its id."""
    response = await client.post(f"{API}/projects", json={"name": name}, headers=headers)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


async def create_kb(
    client: httpx.AsyncClient, headers: dict[str, str], project_id: str, **body: Any
) -> dict[str, Any]:
    """Create a knowledge base and return its JSON."""
    response = await client.post(
        f"{API}/projects/{project_id}/knowledge-bases",
        json={"name": "kb", **body},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


def kb_url(project_id: str, kb_id: str) -> str:
    """URL of one knowledge base."""
    return f"{API}/projects/{project_id}/knowledge-bases/{kb_id}"


async def upload(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    project_id: str,
    kb_id: str,
    filename: str,
    data: bytes,
) -> httpx.Response:
    """Upload a file to a knowledge base."""
    return await client.post(
        f"{kb_url(project_id, kb_id)}/documents",
        files={"file": (filename, data, "application/octet-stream")},
        headers=headers,
    )


async def upload_ok(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    project_id: str,
    kb_id: str,
    filename: str,
    data: bytes,
) -> dict[str, Any]:
    """Upload and assert 202; return the document JSON."""
    response = await upload(client, headers, project_id, kb_id, filename, data)
    assert response.status_code == 202, response.text
    result: dict[str, Any] = response.json()
    return result
