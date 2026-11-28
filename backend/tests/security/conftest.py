"""Fixtures for API-level security tests: a populated tenant to attack from another account."""

import asyncio
import uuid
from dataclasses import dataclass
from typing import Any

import httpx
import pytest

from tests.conftest import RegisterUser

API = "/api/v1"
UPLOAD_TEXT = b"Tenant A confidential handbook. The launch code word is aurora.\n"
INPUT_NODE_ID = "input_1"
OUTPUT_NODE_ID = "output_1"
# A request that should be rejected must answer quickly; an SSE stream that was wrongly
# opened would otherwise block the test forever.
REQUEST_TIMEOUT_SECONDS = 30.0


def simple_graph() -> dict[str, object]:
    """A valid two-node graph: Input -> Output."""
    return {
        "schema_version": 1,
        "nodes": [
            {"id": INPUT_NODE_ID, "type": "core.input", "config": {"name": "question"}},
            {"id": OUTPUT_NODE_ID, "type": "core.output", "config": {"name": "answer"}},
        ],
        "edges": [
            {
                "id": "e1",
                "source": INPUT_NODE_ID,
                "source_port": "text",
                "target": OUTPUT_NODE_ID,
                "target_port": "value",
            }
        ],
        "viewport": {},
    }


async def bounded_request(
    client: httpx.AsyncClient, method: str, url: str, **kwargs: Any
) -> httpx.Response:
    """Send a request, failing the test if no response arrives within the timeout."""
    try:
        return await asyncio.wait_for(
            client.request(method, url, **kwargs), timeout=REQUEST_TIMEOUT_SECONDS
        )
    except TimeoutError:
        pytest.fail(f"{method} {url} did not respond within {REQUEST_TIMEOUT_SECONDS}s")


def assert_created(response: httpx.Response, status: int = 201) -> dict[str, object]:
    """Assert a creation status and return the JSON body."""
    assert response.status_code == status, response.text
    body: dict[str, object] = response.json()
    return body


@dataclass(frozen=True)
class Tenant:
    """IDs of resources owned by one user, plus that user's auth headers."""

    headers: dict[str, str]
    project_id: str
    kb_id: str
    document_id: str
    flow_id: str
    run_id: str
    session_id: str
    message_id: str


@pytest.fixture
async def tenant_a(client: httpx.AsyncClient, register_user: RegisterUser) -> Tenant:
    """User A with a project, KB, uploaded document, flow + run and a playground exchange."""
    headers = await register_user(email=f"a-{uuid.uuid4().hex[:8]}@example.com")
    project = assert_created(
        await client.post(f"{API}/projects", json={"name": "A project"}, headers=headers)
    )
    pid = project["id"]
    kb = assert_created(
        await client.post(
            f"{API}/projects/{pid}/knowledge-bases", json={"name": "A KB"}, headers=headers
        )
    )
    kbid = kb["id"]
    document = assert_created(
        await client.post(
            f"{API}/projects/{pid}/knowledge-bases/{kbid}/documents",
            files={"file": ("handbook.txt", UPLOAD_TEXT, "text/plain")},
            headers=headers,
        ),
        status=202,
    )
    flow = assert_created(
        await client.post(
            f"{API}/projects/{pid}/flows",
            json={"name": "A flow", "graph": simple_graph()},
            headers=headers,
        )
    )
    run = assert_created(
        await client.post(
            f"{API}/projects/{pid}/flows/{flow['id']}/runs",
            json={"inputs": {INPUT_NODE_ID: "hello"}},
            headers=headers,
        ),
        status=202,
    )
    session = assert_created(
        await client.post(
            f"{API}/projects/{pid}/playground/sessions",
            json={"title": "A session", "knowledge_base_id": kbid},
            headers=headers,
        )
    )
    exchange = assert_created(
        await client.post(
            f"{API}/projects/{pid}/playground/sessions/{session['id']}/messages",
            json={"question": "What is the code word?", "knowledge_base_id": kbid, "config": {}},
            headers=headers,
        ),
        status=202,
    )
    assistant = exchange["assistant_message"]
    assert isinstance(assistant, dict)
    return Tenant(
        headers=headers,
        project_id=str(pid),
        kb_id=str(kbid),
        document_id=str(document["id"]),
        flow_id=str(flow["id"]),
        run_id=str(run["id"]),
        session_id=str(session["id"]),
        message_id=str(assistant["id"]),
    )


@pytest.fixture
async def tenant_b_headers(register_user: RegisterUser) -> dict[str, str]:
    """A second, unrelated user (separate personal organization)."""
    return await register_user(email=f"b-{uuid.uuid4().hex[:8]}@example.com")
