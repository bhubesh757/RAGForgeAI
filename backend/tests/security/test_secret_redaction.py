"""Secrets supplied to flows or runs never come back in API responses, traces or events."""

import httpx
import pytest

from tests.conftest import DrainJobs
from tests.security.conftest import (
    API,
    INPUT_NODE_ID,
    assert_created,
    bounded_request,
    simple_graph,
)

pytestmark = pytest.mark.integration

# Built at runtime so the literal never appears in source (keeps secret scanners quiet).
FAKE_KEY = "sk-ant-" + "redactiontest" * 3


@pytest.fixture
async def project_url(client: httpx.AsyncClient, auth_headers: dict[str, str]) -> str:
    project = assert_created(
        await client.post(f"{API}/projects", json={"name": "secrets"}, headers=auth_headers)
    )
    return f"{API}/projects/{project['id']}"


async def test_secret_like_run_inputs_redacted_in_traces(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    project_url: str,
    drain_jobs: DrainJobs,
) -> None:
    flow = assert_created(
        await client.post(
            f"{project_url}/flows",
            json={"name": "redaction", "graph": simple_graph()},
            headers=auth_headers,
        )
    )
    run_response = await client.post(
        f"{project_url}/flows/{flow['id']}/runs",
        json={"inputs": {INPUT_NODE_ID: "hello", "api_key": FAKE_KEY}},
        headers=auth_headers,
    )
    if run_response.status_code == 422:
        return  # unknown input keys rejected up-front: nothing to leak
    assert run_response.status_code == 202, run_response.text
    run_id = run_response.json()["id"]
    assert FAKE_KEY not in run_response.text
    await drain_jobs()

    for path in (f"/runs/{run_id}", f"/runs/{run_id}/events", "/runs"):
        response = await bounded_request(
            client, "GET", f"{project_url}{path}", headers=auth_headers
        )
        assert response.status_code == 200, response.text
        assert FAKE_KEY not in response.text, f"secret leaked via {path}"


async def test_secret_in_node_config_not_returned_raw(
    client: httpx.AsyncClient, auth_headers: dict[str, str], project_url: str
) -> None:
    """Flow config must hold secret *references*; a raw key is rejected or never echoed back."""
    graph = simple_graph()
    nodes = graph["nodes"]
    assert isinstance(nodes, list)
    nodes[0]["config"] = {"name": "question", "api_key": FAKE_KEY}
    created = await client.post(
        f"{project_url}/flows", json={"name": "raw-secret", "graph": graph}, headers=auth_headers
    )
    if created.status_code == 422:
        return
    assert created.status_code == 201, created.text
    assert FAKE_KEY not in created.text
    flow_url = f"{project_url}/flows/{created.json()['id']}"
    for url in (flow_url, f"{project_url}/flows"):
        response = await client.get(url, headers=auth_headers)
        assert FAKE_KEY not in response.text, f"secret echoed by {url}"
    validation = await client.post(f"{flow_url}/validate", json={}, headers=auth_headers)
    assert validation.json()["valid"] is False, "unknown config keys must fail validation"
