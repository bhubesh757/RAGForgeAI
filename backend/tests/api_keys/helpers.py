"""TEST-ONLY helpers shared by the API key, deployment and MCP tests."""

from typing import Any

import httpx

from tests.api.helpers import API, linear_graph_json


def bearer(token: str) -> dict[str, str]:
    """Authorization header for an API key token."""
    return {"Authorization": f"Bearer {token}"}


async def create_api_key(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    project_id: str,
    scopes: list[str] | None = None,
    name: str = "key",
) -> tuple[dict[str, Any], str]:
    """Create an API key; returns (ApiKeyOut, token)."""
    body: dict[str, Any] = {"name": name}
    if scopes is not None:
        body["scopes"] = scopes
    response = await client.post(
        f"{API}/projects/{project_id}/api-keys", json=body, headers=headers
    )
    assert response.status_code == 201, response.text
    data = response.json()
    return data["api_key"], data["token"]


async def create_versioned_flow(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    project_id: str,
    graph: dict[str, Any] | None = None,
) -> tuple[str, dict[str, Any]]:
    """Create a flow and save version 1; returns (flow_id, FlowVersionOut)."""
    flow = await client.post(
        f"{API}/projects/{project_id}/flows",
        json={"name": "Flow", "graph": graph or linear_graph_json()},
        headers=headers,
    )
    assert flow.status_code == 201, flow.text
    flow_id = str(flow.json()["id"])
    version = await client.post(
        f"{API}/projects/{project_id}/flows/{flow_id}/versions", json={}, headers=headers
    )
    assert version.status_code == 201, version.text
    return flow_id, version.json()


async def create_deployment(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    project_id: str,
    flow_id: str,
    **body: Any,
) -> dict[str, Any]:
    """Create a deployment and return its JSON."""
    response = await client.post(
        f"{API}/projects/{project_id}/deployments",
        json={"flow_id": flow_id, "name": "My Deployment", **body},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result
