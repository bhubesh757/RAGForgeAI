"""Project CRUD, overview and tenant isolation."""

import httpx
import pytest

from tests.api.helpers import API, create_project, linear_graph_json

pytestmark = pytest.mark.integration


async def test_project_crud(client: httpx.AsyncClient, auth_headers: dict[str, str]) -> None:
    created = await client.post(
        f"{API}/projects", json={"name": "Alpha", "description": "first"}, headers=auth_headers
    )
    assert created.status_code == 201
    project = created.json()
    assert set(project) == {"id", "name", "description", "created_at", "updated_at"}
    pid = project["id"]
    await create_project(client, auth_headers, "Beta")

    listing = (await client.get(f"{API}/projects", headers=auth_headers)).json()["items"]
    assert [p["name"] for p in listing] == ["Beta", "Alpha"]

    patched = await client.patch(
        f"{API}/projects/{pid}", json={"name": "Alpha 2"}, headers=auth_headers
    )
    assert patched.status_code == 200
    assert patched.json()["name"] == "Alpha 2"
    assert patched.json()["description"] == "first"

    fetched = await client.get(f"{API}/projects/{pid}", headers=auth_headers)
    assert fetched.json()["name"] == "Alpha 2"

    assert (await client.delete(f"{API}/projects/{pid}", headers=auth_headers)).status_code == 204
    assert (await client.get(f"{API}/projects/{pid}", headers=auth_headers)).status_code == 404


@pytest.mark.parametrize(
    "payload", [{"name": ""}, {"name": "   "}, {"name": "x" * 201}, {"nam": "x"}]
)
async def test_project_input_validation(
    client: httpx.AsyncClient, auth_headers: dict[str, str], payload: dict[str, str]
) -> None:
    response = await client.post(f"{API}/projects", json=payload, headers=auth_headers)
    assert response.status_code == 422


async def test_overview_counts(
    client: httpx.AsyncClient, auth_headers: dict[str, str], drain_jobs
) -> None:
    pid = await create_project(client, auth_headers)
    flow = await client.post(
        f"{API}/projects/{pid}/flows",
        json={"name": "F", "graph": linear_graph_json()},
        headers=auth_headers,
    )
    fid = flow.json()["id"]
    run = await client.post(
        f"{API}/projects/{pid}/flows/{fid}/runs",
        json={"inputs": {"in": "hi"}},
        headers=auth_headers,
    )
    assert run.status_code == 202, run.text
    await drain_jobs()
    overview = (await client.get(f"{API}/projects/{pid}/overview", headers=auth_headers)).json()
    assert overview["project"]["id"] == pid
    assert overview["counts"] == {"knowledge_bases": 0, "documents": 0, "flows": 1, "runs": 1}
    assert [r["id"] for r in overview["recent_runs"]] == [run.json()["id"]]
    assert overview["recent_runs"][0]["status"] == "succeeded"
    assert "graph_snapshot" not in overview["recent_runs"][0]


async def test_tenant_isolation(client: httpx.AsyncClient, register_user, drain_jobs) -> None:
    alice = await register_user("alice@example.com")
    bob = await register_user("bob@example.com")
    pid = await create_project(client, alice, "Alice's")
    flow = await client.post(
        f"{API}/projects/{pid}/flows",
        json={"name": "F", "graph": linear_graph_json()},
        headers=alice,
    )
    fid = flow.json()["id"]
    run = await client.post(
        f"{API}/projects/{pid}/flows/{fid}/runs", json={"inputs": {"in": "x"}}, headers=alice
    )
    rid = run.json()["id"]
    session = await client.post(f"{API}/projects/{pid}/playground/sessions", json={}, headers=alice)
    sid = session.json()["id"]
    await drain_jobs()

    assert (await client.get(f"{API}/projects", headers=bob)).json()["items"] == []
    for method, path in [
        ("GET", f"/projects/{pid}"),
        ("PATCH", f"/projects/{pid}"),
        ("DELETE", f"/projects/{pid}"),
        ("GET", f"/projects/{pid}/overview"),
        ("GET", f"/projects/{pid}/flows"),
        ("GET", f"/projects/{pid}/flows/{fid}"),
        ("PUT", f"/projects/{pid}/flows/{fid}"),
        ("DELETE", f"/projects/{pid}/flows/{fid}"),
        ("POST", f"/projects/{pid}/flows/{fid}/validate"),
        ("POST", f"/projects/{pid}/flows/{fid}/versions"),
        ("POST", f"/projects/{pid}/flows/{fid}/runs"),
        ("GET", f"/projects/{pid}/runs"),
        ("GET", f"/projects/{pid}/runs/{rid}"),
        ("GET", f"/projects/{pid}/runs/{rid}/events"),
        ("GET", f"/projects/{pid}/runs/{rid}/stream"),
        ("POST", f"/projects/{pid}/runs/{rid}/cancel"),
        ("GET", f"/projects/{pid}/playground/sessions"),
        ("GET", f"/projects/{pid}/playground/sessions/{sid}/messages"),
        ("DELETE", f"/projects/{pid}/playground/sessions/{sid}"),
    ]:
        body = {"inputs": {}} if path.endswith("/runs") and method == "POST" else {}
        response = await client.request(
            method, f"{API}{path}", json=body if method != "GET" else None, headers=bob
        )
        assert response.status_code == 404, (method, path, response.status_code)
        assert response.json()["error"]["code"] == "not_found"

    # Bob's own project cannot be used to reach Alice's children either
    bob_pid = await create_project(client, bob, "Bob's")
    assert (
        await client.get(f"{API}/projects/{bob_pid}/flows/{fid}", headers=bob)
    ).status_code == 404
    assert (
        await client.get(f"{API}/projects/{bob_pid}/runs/{rid}", headers=bob)
    ).status_code == 404
    assert (
        await client.get(
            f"{API}/projects/{bob_pid}/playground/sessions/{sid}/messages", headers=bob
        )
    ).status_code == 404
    # Alice still has everything
    assert (await client.get(f"{API}/projects/{pid}/runs/{rid}", headers=alice)).status_code == 200
