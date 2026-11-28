"""Cross-tenant access: another organization's resources are invisible (404), never 403/200."""

import httpx
import pytest

from tests.security.conftest import (
    API,
    INPUT_NODE_ID,
    Tenant,
    assert_created,
    bounded_request,
    simple_graph,
)

pytestmark = pytest.mark.integration


def _foreign_routes(a: Tenant) -> list[tuple[str, str, dict[str, object] | None]]:
    """Every project-scoped route, addressed at tenant A's resources."""
    p = f"/projects/{a.project_id}"
    kb = f"{p}/knowledge-bases/{a.kb_id}"
    doc = f"{kb}/documents/{a.document_id}"
    flow = f"{p}/flows/{a.flow_id}"
    run = f"{p}/runs/{a.run_id}"
    sess = f"{p}/playground/sessions/{a.session_id}"
    return [
        ("GET", p, None),
        ("PATCH", p, {"name": "pwned"}),
        ("DELETE", p, None),
        ("GET", f"{p}/overview", None),
        ("GET", f"{p}/knowledge-bases", None),
        ("POST", f"{p}/knowledge-bases", {"name": "intruder"}),
        ("GET", kb, None),
        ("PATCH", kb, {"name": "pwned"}),
        ("DELETE", kb, None),
        ("GET", f"{kb}/documents", None),
        ("GET", doc, None),
        ("DELETE", doc, None),
        ("POST", f"{doc}/reindex", None),
        ("GET", f"{doc}/chunks", None),
        ("POST", f"{kb}/search", {"query": "code word"}),
        ("GET", f"{p}/flows", None),
        ("POST", f"{p}/flows", {"name": "intruder"}),
        ("GET", flow, None),
        ("PUT", flow, {"name": "pwned"}),
        ("DELETE", flow, None),
        ("POST", f"{flow}/validate", {}),
        ("GET", f"{flow}/versions", None),
        ("POST", f"{flow}/versions", {}),
        ("POST", f"{flow}/runs", {"inputs": {INPUT_NODE_ID: "x"}}),
        ("GET", f"{p}/runs", None),
        ("GET", run, None),
        ("GET", f"{run}/events", None),
        ("GET", f"{run}/stream", None),
        ("POST", f"{run}/cancel", None),
        ("GET", f"{p}/playground/sessions", None),
        ("POST", f"{p}/playground/sessions", {"title": "intruder"}),
        ("DELETE", sess, None),
        ("GET", f"{sess}/messages", None),
        (
            "POST",
            f"{sess}/messages",
            {"question": "code word?", "knowledge_base_id": a.kb_id, "config": {}},
        ),
        ("DELETE", f"{sess}/messages", None),
        ("POST", f"{sess}/messages/{a.message_id}/feedback", {"rating": 1}),
    ]


async def test_foreign_project_routes_return_404(
    client: httpx.AsyncClient, tenant_a: Tenant, tenant_b_headers: dict[str, str]
) -> None:
    unexpected: list[str] = []
    for method, path, body in _foreign_routes(tenant_a):
        response = await bounded_request(
            client, method, f"{API}{path}", json=body, headers=tenant_b_headers
        )
        if response.status_code != 404 or response.json()["error"]["code"] != "not_found":
            unexpected.append(f"{method} {path} -> {response.status_code}")
    assert not unexpected, "cross-tenant access not hidden:\n" + "\n".join(unexpected)

    # Nothing of A's was changed or deleted by the attempts above.
    project = await client.get(f"{API}/projects/{tenant_a.project_id}", headers=tenant_a.headers)
    assert project.status_code == 200
    assert project.json()["name"] == "A project"
    kb = await client.get(
        f"{API}/projects/{tenant_a.project_id}/knowledge-bases/{tenant_a.kb_id}",
        headers=tenant_a.headers,
    )
    assert kb.status_code == 200


async def test_foreign_upload_rejected(
    client: httpx.AsyncClient, tenant_a: Tenant, tenant_b_headers: dict[str, str]
) -> None:
    response = await client.post(
        f"{API}/projects/{tenant_a.project_id}/knowledge-bases/{tenant_a.kb_id}/documents",
        files={"file": ("evil.txt", b"injected", "text/plain")},
        headers=tenant_b_headers,
    )
    assert response.status_code == 404, response.text


async def test_sse_stream_query_token_is_tenant_checked(
    client: httpx.AsyncClient, tenant_a: Tenant, tenant_b_headers: dict[str, str]
) -> None:
    token = tenant_b_headers["Authorization"].removeprefix("Bearer ")
    response = await bounded_request(
        client,
        "GET",
        f"{API}/projects/{tenant_a.project_id}/runs/{tenant_a.run_id}/stream",
        params={"access_token": token},
    )
    assert response.status_code == 404, response.text


async def test_foreign_children_not_reachable_through_own_project(
    client: httpx.AsyncClient, tenant_a: Tenant, tenant_b_headers: dict[str, str]
) -> None:
    """IDOR via mixed IDs: B's own project path with A's child IDs must 404."""
    own = assert_created(
        await client.post(f"{API}/projects", json={"name": "B project"}, headers=tenant_b_headers)
    )
    p = f"{API}/projects/{own['id']}"
    paths = [
        f"{p}/knowledge-bases/{tenant_a.kb_id}",
        f"{p}/knowledge-bases/{tenant_a.kb_id}/documents",
        f"{p}/knowledge-bases/{tenant_a.kb_id}/documents/{tenant_a.document_id}",
        f"{p}/knowledge-bases/{tenant_a.kb_id}/documents/{tenant_a.document_id}/chunks",
        f"{p}/flows/{tenant_a.flow_id}",
        f"{p}/runs/{tenant_a.run_id}",
        f"{p}/runs/{tenant_a.run_id}/events",
        f"{p}/playground/sessions/{tenant_a.session_id}/messages",
    ]
    leaked = []
    for path in paths:
        response = await client.get(path, headers=tenant_b_headers)
        if response.status_code != 404:
            leaked.append(f"GET {path} -> {response.status_code}")
    assert not leaked, "\n".join(leaked)


async def test_foreign_kb_cannot_be_referenced_from_own_resources(
    client: httpx.AsyncClient, tenant_a: Tenant, tenant_b_headers: dict[str, str]
) -> None:
    """B cannot point a flow node or a playground question at A's knowledge base."""
    own = assert_created(
        await client.post(f"{API}/projects", json={"name": "B project"}, headers=tenant_b_headers)
    )
    p = f"{API}/projects/{own['id']}"
    graph = simple_graph()
    nodes = graph["nodes"]
    assert isinstance(nodes, list)
    nodes.append(
        {
            "id": "kb_1",
            "type": "rag.knowledge_base",
            "config": {"knowledge_base_id": tenant_a.kb_id},
        }
    )
    flow = assert_created(
        await client.post(f"{p}/flows", json={"name": "B flow"}, headers=tenant_b_headers)
    )
    validation = await client.post(
        f"{p}/flows/{flow['id']}/validate", json={"graph": graph}, headers=tenant_b_headers
    )
    assert validation.status_code == 200, validation.text
    assert validation.json()["valid"] is False
    assert any(issue["node_id"] == "kb_1" for issue in validation.json()["issues"])

    session = assert_created(
        await client.post(f"{p}/playground/sessions", json={}, headers=tenant_b_headers)
    )
    ask = await client.post(
        f"{p}/playground/sessions/{session['id']}/messages",
        json={"question": "code word?", "knowledge_base_id": tenant_a.kb_id, "config": {}},
        headers=tenant_b_headers,
    )
    assert ask.status_code in {404, 422}, ask.text


async def test_lists_do_not_include_foreign_resources(
    client: httpx.AsyncClient, tenant_a: Tenant, tenant_b_headers: dict[str, str]
) -> None:
    response = await client.get(f"{API}/projects", headers=tenant_b_headers)
    assert response.status_code == 200, response.text
    assert tenant_a.project_id not in {item["id"] for item in response.json()["items"]}
