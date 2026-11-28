"""Flow CRUD, validation, versions, restore and run submission over HTTP."""

import httpx
import pytest

from tests.api.helpers import API, create_project, linear_graph_json

pytestmark = pytest.mark.integration


async def _flow(
    client: httpx.AsyncClient, headers: dict[str, str], pid: str, graph: dict | None = None
) -> dict:
    body = {"name": "Flow", "description": "d"}
    if graph is not None:
        body["graph"] = graph
    response = await client.post(f"{API}/projects/{pid}/flows", json=body, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


async def test_flow_crud_and_draft_save(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    pid = await create_project(client, auth_headers)
    flow = await _flow(client, auth_headers, pid)
    assert flow["graph"]["nodes"] == []
    assert flow["graph"]["schema_version"] == 1
    assert flow["latest_version"] == 0
    fid = flow["id"]

    graph = linear_graph_json(
        [{"id": "t", "type": "core.text_transform", "config": {}, "position": {"x": 5, "y": 6}}]
    )
    saved = await client.put(
        f"{API}/projects/{pid}/flows/{fid}",
        json={"graph": graph, "name": "Renamed"},
        headers=auth_headers,
    )
    assert saved.status_code == 200
    reloaded = (await client.get(f"{API}/projects/{pid}/flows/{fid}", headers=auth_headers)).json()
    assert reloaded["name"] == "Renamed"
    assert [n["id"] for n in reloaded["graph"]["nodes"]] == ["in", "t", "out"]
    assert reloaded["graph"]["nodes"][1]["position"] == {"x": 5.0, "y": 6.0}

    summaries = (await client.get(f"{API}/projects/{pid}/flows", headers=auth_headers)).json()[
        "items"
    ]
    assert summaries[0]["node_count"] == 3

    assert (
        await client.delete(f"{API}/projects/{pid}/flows/{fid}", headers=auth_headers)
    ).status_code == 204
    assert (
        await client.get(f"{API}/projects/{pid}/flows/{fid}", headers=auth_headers)
    ).status_code == 404


async def test_draft_schema_is_enforced(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    pid = await create_project(client, auth_headers)
    bad = {"nodes": [{"id": "has space", "type": "core.input"}], "edges": []}
    response = await client.post(
        f"{API}/projects/{pid}/flows", json={"name": "x", "graph": bad}, headers=auth_headers
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "request_validation_failed"


async def test_validate_endpoint(client: httpx.AsyncClient, auth_headers: dict[str, str]) -> None:
    pid = await create_project(client, auth_headers)
    fid = (await _flow(client, auth_headers, pid, linear_graph_json()))["id"]
    ok = await client.post(f"{API}/projects/{pid}/flows/{fid}/validate", headers=auth_headers)
    assert ok.json() == {"valid": True, "issues": []}
    broken = linear_graph_json(
        [{"id": "c", "type": "core.condition", "config": {"operator": "regex", "value": "("}}]
    )
    result = await client.post(
        f"{API}/projects/{pid}/flows/{fid}/validate", json={"graph": broken}, headers=auth_headers
    )
    body = result.json()
    assert body["valid"] is False
    codes = {i["code"] for i in body["issues"]}
    assert "invalid_config" in codes
    assert "edge_unknown_port" in codes  # condition has no 'text' output port


async def test_versions_and_restore(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    pid = await create_project(client, auth_headers)
    graph_v1 = linear_graph_json()
    fid = (await _flow(client, auth_headers, pid, graph_v1))["id"]
    v1 = await client.post(
        f"{API}/projects/{pid}/flows/{fid}/versions", json={"note": "first"}, headers=auth_headers
    )
    assert v1.status_code == 201
    assert (v1.json()["version"], v1.json()["note"]) == (1, "first")

    graph_v2 = linear_graph_json(
        [{"id": "t", "type": "core.text_transform", "config": {"operation": "uppercase"}}]
    )
    await client.put(
        f"{API}/projects/{pid}/flows/{fid}", json={"graph": graph_v2}, headers=auth_headers
    )
    v2 = await client.post(f"{API}/projects/{pid}/flows/{fid}/versions", headers=auth_headers)
    assert v2.json()["version"] == 2

    versions = (
        await client.get(f"{API}/projects/{pid}/flows/{fid}/versions", headers=auth_headers)
    ).json()["items"]
    assert [v["version"] for v in versions] == [2, 1]
    fetched = (
        await client.get(f"{API}/projects/{pid}/flows/{fid}/versions/1", headers=auth_headers)
    ).json()
    assert len(fetched["graph"]["nodes"]) == 2
    assert (
        await client.get(f"{API}/projects/{pid}/flows/{fid}/versions/9", headers=auth_headers)
    ).status_code == 404

    restored = await client.post(
        f"{API}/projects/{pid}/flows/{fid}/versions/1/restore", headers=auth_headers
    )
    assert restored.status_code == 200
    assert len(restored.json()["graph"]["nodes"]) == 2
    assert restored.json()["latest_version"] == 2
    still_v2 = (
        await client.get(f"{API}/projects/{pid}/flows/{fid}/versions/2", headers=auth_headers)
    ).json()
    assert len(still_v2["graph"]["nodes"]) == 3  # versions are immutable


async def test_invalid_draft_cannot_be_versioned_or_run(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    pid = await create_project(client, auth_headers)
    graph = {"nodes": [{"id": "x", "type": "acme.unknown"}], "edges": []}
    fid = (await _flow(client, auth_headers, pid, graph))["id"]
    version = await client.post(f"{API}/projects/{pid}/flows/{fid}/versions", headers=auth_headers)
    assert version.status_code == 422
    assert version.json()["error"]["code"] == "validation_failed"
    assert version.json()["error"]["details"]["issues"][0]["code"] == "unknown_node_type"
    run = await client.post(
        f"{API}/projects/{pid}/flows/{fid}/runs", json={"inputs": {}}, headers=auth_headers
    )
    assert run.status_code == 422


async def test_run_draft_and_version(
    client: httpx.AsyncClient, auth_headers: dict[str, str], drain_jobs
) -> None:
    pid = await create_project(client, auth_headers)
    fid = (await _flow(client, auth_headers, pid, linear_graph_json()))["id"]
    await client.post(f"{API}/projects/{pid}/flows/{fid}/versions", headers=auth_headers)
    upper = linear_graph_json(
        [{"id": "t", "type": "core.text_transform", "config": {"operation": "uppercase"}}]
    )
    await client.put(
        f"{API}/projects/{pid}/flows/{fid}", json={"graph": upper}, headers=auth_headers
    )

    draft_run = await client.post(
        f"{API}/projects/{pid}/flows/{fid}/runs",
        json={"inputs": {"in": "abc"}},
        headers=auth_headers,
    )
    assert draft_run.status_code == 202, draft_run.text
    assert draft_run.json()["status"] == "queued"
    assert draft_run.json()["flow_version"] is None
    v1_run = await client.post(
        f"{API}/projects/{pid}/flows/{fid}/runs",
        json={"inputs": {"in": "abc"}, "version": 1},
        headers=auth_headers,
    )
    assert v1_run.json()["flow_version"] == 1
    missing_input = await client.post(
        f"{API}/projects/{pid}/flows/{fid}/runs", json={"inputs": {}}, headers=auth_headers
    )
    assert missing_input.status_code == 422
    assert missing_input.json()["error"]["details"]["issues"][-1]["code"] == "missing_run_input"

    assert await drain_jobs() == 2
    draft = (
        await client.get(
            f"{API}/projects/{pid}/runs/{draft_run.json()['id']}", headers=auth_headers
        )
    ).json()
    v1 = (
        await client.get(f"{API}/projects/{pid}/runs/{v1_run.json()['id']}", headers=auth_headers)
    ).json()
    assert draft["status"] == v1["status"] == "succeeded"
    assert draft["outputs"] == {"out": "ABC"}
    assert v1["outputs"] == {"out": "abc"}
    assert [n["node_id"] for n in draft["node_runs"]] == ["in", "t", "out"]


async def test_raw_secrets_in_node_config_are_rejected(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    pid = await create_project(client, auth_headers)
    secret = "sk-test-raw-secret-value-1234567890"
    graph = linear_graph_json()
    graph["nodes"][0]["config"] = {"name": "q", "nested": {"api_key": secret}}
    created = await client.post(
        f"{API}/projects/{pid}/flows", json={"name": "s", "graph": graph}, headers=auth_headers
    )
    assert created.status_code == 422
    body = created.json()["error"]
    assert body["code"] == "validation_failed"
    assert body["details"]["fields"] == ["nodes.in.config.nested.api_key"]
    assert secret not in created.text

    flow = await _flow(client, auth_headers, pid, linear_graph_json())
    updated = await client.put(
        f"{API}/projects/{pid}/flows/{flow['id']}", json={"graph": graph}, headers=auth_headers
    )
    assert updated.status_code == 422
    stored = await client.get(f"{API}/projects/{pid}/flows/{flow['id']}", headers=auth_headers)
    assert secret not in stored.text

    benign = linear_graph_json([{"id": "t", "type": "core.text_transform", "config": {}}])
    benign["nodes"][0]["config"] = {"name": "q", "max_tokens": 5}
    ok = await client.post(
        f"{API}/projects/{pid}/flows", json={"name": "b", "graph": benign}, headers=auth_headers
    )
    assert ok.status_code == 201, ok.text
