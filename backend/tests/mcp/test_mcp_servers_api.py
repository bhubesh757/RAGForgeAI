"""External MCP server registry API, the MCP Tool node and Agent-node MCP tools."""

import uuid
from typing import Any

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.mcp import client as client_module
from app.mcp.agent_tools import agent_tool_name, mcp_agent_tools
from app.nodes.contract import NodeExecutionContext
from app.nodes.tools.mcp_tool import input_text, render_arguments
from tests.api.helpers import API, create_project
from tests.api_keys.helpers import create_api_key
from tests.conftest import RegisterUser
from tests.mcp.fake_server import FakeMcpServer
from tests.mcp.helpers import indexed_kb

pytestmark = pytest.mark.integration

FAKE_URL = "http://fake-mcp.test/mcp"
SELF_URL = "http://ragforge.test/api/v1/mcp"


@pytest.fixture
def fake_server(monkeypatch: pytest.MonkeyPatch) -> FakeMcpServer:
    """Route MCP client traffic to an in-process fake server."""
    server = FakeMcpServer()
    monkeypatch.setattr(client_module, "transport_factory", server.transport)
    return server


@pytest.fixture
def self_server(monkeypatch: pytest.MonkeyPatch) -> None:
    """Route MCP client traffic to RAGForge's own MCP endpoint (ASGI, in-process)."""
    from app.main import create_app

    app = create_app()
    monkeypatch.setattr(client_module, "transport_factory", lambda: httpx.ASGITransport(app=app))


async def _server(
    client: httpx.AsyncClient, headers: dict[str, str], pid: str, **body: Any
) -> dict[str, Any]:
    response = await client.post(
        f"{API}/projects/{pid}/mcp-servers",
        json={"name": "Fake Tools", "url": FAKE_URL, **body},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


async def _secret(
    client: httpx.AsyncClient, headers: dict[str, str], pid: str, name: str, value: str
) -> None:
    response = await client.post(
        f"{API}/projects/{pid}/secrets", json={"name": name, "value": value}, headers=headers
    )
    assert response.status_code == 201, response.text


async def test_crud_refresh_and_call(
    client: httpx.AsyncClient, auth_headers: dict[str, str], fake_server: FakeMcpServer
) -> None:
    pid = await create_project(client, auth_headers)
    fake = "tok-1234567890abcd"  # gitleaks:allow (test fixture)
    await _secret(client, auth_headers, pid, "FAKE_MCP_TOKEN", fake)
    server = await _server(client, auth_headers, pid, headers_credential="FAKE_MCP_TOKEN")
    assert server["header_name"] == "Authorization"
    assert server["headers_credential"] == "FAKE_MCP_TOKEN"
    assert server["enabled"] is True
    assert server["tools"] == []
    assert server["last_refreshed_at"] is None
    url = f"{API}/projects/{pid}/mcp-servers/{server['id']}"

    refresh = await client.post(f"{url}/refresh", headers=auth_headers)
    assert refresh.status_code == 200, refresh.text
    assert [tool["name"] for tool in refresh.json()["tools"]] == ["echo", "fail", "weird name!"]
    assert refresh.json()["tools"][0]["input_schema"]["required"] == ["text"]
    assert fake_server.requests[0].headers["authorization"] == "Bearer tok-1234567890abcd"
    listing = await client.get(f"{API}/projects/{pid}/mcp-servers", headers=auth_headers)
    [item] = listing.json()["items"]
    assert len(item["tools"]) == 3
    assert item["last_refreshed_at"] is not None
    assert "tok-1234567890abcd" not in listing.text

    call = await client.post(
        f"{url}/call", json={"tool": "echo", "arguments": {"text": "yo"}}, headers=auth_headers
    )
    assert call.status_code == 200
    assert call.json() == {"content": [{"type": "text", "text": "echo: yo"}], "is_error": False}
    failed = await client.post(f"{url}/call", json={"tool": "fail"}, headers=auth_headers)
    assert failed.json()["is_error"] is True
    unknown = await client.post(f"{url}/call", json={"tool": "missing"}, headers=auth_headers)
    assert unknown.status_code == 502
    assert unknown.json()["error"]["code"] == "mcp_server_error"

    patched = await client.patch(
        url,
        json={"enabled": False, "header_name": "X-Api-Key", "headers_credential": None},
        headers=auth_headers,
    )
    assert patched.status_code == 200
    assert patched.json()["enabled"] is False
    assert patched.json()["headers_credential"] is None
    assert patched.json()["header_name"] == "X-Api-Key"
    assert len(patched.json()["tools"]) == 3
    disabled = await client.post(f"{url}/call", json={"tool": "echo"}, headers=auth_headers)
    assert disabled.status_code == 409

    moved = await client.patch(url, json={"url": "http://other.test/mcp"}, headers=auth_headers)
    assert moved.json()["tools"] == []

    assert (await client.delete(url, headers=auth_headers)).status_code == 204
    assert (await client.delete(url, headers=auth_headers)).status_code == 404


async def test_validation_and_conflicts(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pid = await create_project(client, auth_headers)
    base = f"{API}/projects/{pid}/mcp-servers"
    await _server(client, auth_headers, pid)
    dup = await client.post(
        base, json={"name": "Fake Tools", "url": FAKE_URL}, headers=auth_headers
    )
    assert dup.status_code == 409
    for body in [
        {"name": "x", "url": "ftp://x.test"},
        {"name": "x", "url": "http://169.254.169.254/"},
        {"name": "x", "url": FAKE_URL, "headers_credential": "lower-case"},
        {"name": "x", "url": FAKE_URL, "header_name": "Host"},
        {"name": "x", "url": FAKE_URL, "header_name": "Bad Header"},
        {"name": "x", "url": FAKE_URL, "secret": "raw"},
    ]:
        response = await client.post(base, json=body, headers=auth_headers)
        assert response.status_code == 422, (body, response.text)

    monkeypatch.setattr(settings, "mcp_allow_private_networks", False)
    private = await client.post(
        base, json={"name": "local", "url": "http://127.0.0.1:9000/mcp"}, headers=auth_headers
    )
    assert private.status_code == 422
    assert private.json()["error"]["code"] == "mcp_url_not_allowed"


async def test_missing_credential_secret(
    client: httpx.AsyncClient, auth_headers: dict[str, str], fake_server: FakeMcpServer
) -> None:
    pid = await create_project(client, auth_headers)
    server = await _server(client, auth_headers, pid, headers_credential="NOT_THERE")
    refresh = await client.post(
        f"{API}/projects/{pid}/mcp-servers/{server['id']}/refresh", headers=auth_headers
    )
    assert refresh.status_code == 404
    assert refresh.json()["error"]["code"] == "secret_not_found"
    assert fake_server.requests == []


async def test_tenant_isolation(
    client: httpx.AsyncClient, register_user: RegisterUser, fake_server: FakeMcpServer
) -> None:
    alice = await register_user(email="alice-mcp@example.com")
    bob = await register_user(email="bob-mcp@example.com")
    pid = await create_project(client, alice)
    server = await _server(client, alice, pid)
    bob_pid = await create_project(client, bob)
    for method, path in [
        ("GET", f"/projects/{pid}/mcp-servers"),
        ("PATCH", f"/projects/{pid}/mcp-servers/{server['id']}"),
        ("DELETE", f"/projects/{pid}/mcp-servers/{server['id']}"),
        ("POST", f"/projects/{pid}/mcp-servers/{server['id']}/refresh"),
        ("POST", f"/projects/{bob_pid}/mcp-servers/{server['id']}/refresh"),
        ("POST", f"/projects/{bob_pid}/mcp-servers/{server['id']}/call"),
    ]:
        kwargs: dict[str, Any] = {"headers": bob}
        if method in {"PATCH", "POST"}:
            kwargs["json"] = {"tool": "echo"} if path.endswith("/call") else {}
        if path.endswith("/refresh"):
            kwargs.pop("json")
        response = await client.request(method, f"{API}{path}", **kwargs)
        assert response.status_code == 404, (method, path, response.text)
    assert fake_server.requests == []


async def test_ragforge_as_its_own_mcp_server(
    client: httpx.AsyncClient, auth_headers: dict[str, str], self_server: None, drain_jobs: Any
) -> None:
    """Client -> RAGForge MCP endpoint with an API key held in a project secret."""
    pid = await create_project(client, auth_headers)
    kb_id = await indexed_kb(client, auth_headers, pid, drain_jobs)
    _, token = await create_api_key(client, auth_headers, pid, scopes=["mcp"])
    await _secret(client, auth_headers, pid, "RAGFORGE_MCP_KEY", token)
    server = await _server(
        client, auth_headers, pid, name="Self", url=SELF_URL, headers_credential="RAGFORGE_MCP_KEY"
    )
    url = f"{API}/projects/{pid}/mcp-servers/{server['id']}"
    refresh = await client.post(f"{url}/refresh", headers=auth_headers)
    assert refresh.status_code == 200, refresh.text
    assert "search_knowledge_base" in {tool["name"] for tool in refresh.json()["tools"]}
    call = await client.post(
        f"{url}/call",
        json={
            "tool": "search_knowledge_base",
            "arguments": {"knowledge_base_id": kb_id, "query": "code word"},
        },
        headers=auth_headers,
    )
    assert call.status_code == 200, call.text
    assert call.json()["is_error"] is False
    assert "aurora" in call.json()["content"][0]["text"]

    # The MCP Tool node inside a flow run.
    graph = {
        "nodes": [
            {"id": "in", "type": "core.input", "config": {"name": "q"}},
            {
                "id": "mcp",
                "type": "tools.mcp_tool",
                "config": {
                    "server_id": server["id"],
                    "tool": "search_knowledge_base",
                    "arguments": {"knowledge_base_id": kb_id, "query": "{{input}}", "top_k": 1},
                },
            },
            {"id": "out", "type": "core.output", "config": {}},
        ],
        "edges": [
            {
                "id": "e1",
                "source": "in",
                "source_port": "text",
                "target": "mcp",
                "target_port": "input",
            },
            {
                "id": "e2",
                "source": "mcp",
                "source_port": "text",
                "target": "out",
                "target_port": "value",
            },
        ],
    }
    flow = await client.post(
        f"{API}/projects/{pid}/flows",
        json={"name": "MCP flow", "graph": graph},
        headers=auth_headers,
    )
    assert flow.status_code == 201, flow.text
    run = await client.post(
        f"{API}/projects/{pid}/flows/{flow.json()['id']}/runs",
        json={"inputs": {"in": "vacation days"}},
        headers=auth_headers,
    )
    assert run.status_code == 202, run.text
    await drain_jobs()
    detail = (
        await client.get(f"{API}/projects/{pid}/runs/{run.json()['id']}", headers=auth_headers)
    ).json()
    assert detail["status"] == "succeeded", detail
    assert "vacation" in detail["outputs"]["out"]
    assert token not in str(detail)


async def test_mcp_tool_node_validation(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    pid = await create_project(client, auth_headers)
    graph = {
        "nodes": [
            {
                "id": "mcp",
                "type": "tools.mcp_tool",
                "config": {"server_id": str(uuid.uuid4()), "tool": "echo"},
            },
            {"id": "out", "type": "core.output", "config": {}},
        ],
        "edges": [
            {
                "id": "e",
                "source": "mcp",
                "source_port": "text",
                "target": "out",
                "target_port": "value",
            }
        ],
    }
    flow = await client.post(
        f"{API}/projects/{pid}/flows", json={"name": "F", "graph": graph}, headers=auth_headers
    )
    result = await client.post(
        f"{API}/projects/{pid}/flows/{flow.json()['id']}/validate", headers=auth_headers
    )
    codes = {issue["code"] for issue in result.json()["issues"]}
    assert "mcp_server_not_found" in codes
    types = await client.get(f"{API}/node-types", headers=auth_headers)
    node = next(n for n in types.json()["items"] if n["type"] == "tools.mcp_tool")
    assert node["category"] == "tools"


def test_argument_rendering() -> None:
    assert input_text({"text": "answer", "citations": []}) == "answer"
    assert input_text(None) == ""
    assert input_text({"a": 1}) == '{"a": 1}'
    rendered = render_arguments(
        {"q": "find {{input}}", "n": 3, "nested": [{"x": "{{input}}"}]}, "cats"
    )
    assert rendered == {"q": "find cats", "n": 3, "nested": [{"x": "cats"}]}


def test_agent_tool_names() -> None:
    taken: set[str] = set()
    assert agent_tool_name("Fake Tools", "echo", taken) == "mcp_fake_tools_echo"
    assert agent_tool_name("Fake Tools", "echo", taken) == "mcp_fake_tools_echo_2"
    assert agent_tool_name("Fake Tools", "weird name!", taken) == "mcp_fake_tools_weird_name_"
    long_name = agent_tool_name("s" * 80, "t" * 80, taken)
    assert len(long_name) == 64


async def test_mcp_agent_tools(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    fake_server: FakeMcpServer,
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
) -> None:
    pid = await create_project(client, auth_headers)
    await _secret(client, auth_headers, pid, "FAKE_MCP_TOKEN", "tok-agent-0000")
    refreshed = await _server(client, auth_headers, pid, headers_credential="FAKE_MCP_TOKEN")
    await client.post(
        f"{API}/projects/{pid}/mcp-servers/{refreshed['id']}/refresh", headers=auth_headers
    )
    live = await _server(client, auth_headers, pid, name="Live")
    disabled = await _server(client, auth_headers, pid, name="Off", enabled=False)

    other_user_headers = auth_headers
    other_pid = await create_project(client, other_user_headers, name="Other")
    foreign = await _server(client, auth_headers, other_pid, name="Foreign")

    async def _log(level: str, message: str) -> None:
        return None

    ctx = NodeExecutionContext(
        run_id=uuid.uuid4(),
        project_id=uuid.UUID(pid),
        node_id="agent",
        settings=settings,
        session_factory=session_factory,
        emit_log=_log,
    )
    assert await mcp_agent_tools(ctx, []) == []
    tools = await mcp_agent_tools(
        ctx,
        [
            uuid.UUID(refreshed["id"]),
            uuid.UUID(live["id"]),
            uuid.UUID(disabled["id"]),
            uuid.UUID(foreign["id"]),
        ],
    )
    names = [tool.name for tool in tools]
    assert names == [
        "mcp_fake_tools_echo",
        "mcp_fake_tools_fail",
        "mcp_fake_tools_weird_name_",
        "mcp_live_echo",
        "mcp_live_fail",
        "mcp_live_weird_name_",
    ]
    echo = tools[0]
    assert echo.description.startswith("[Fake Tools]")
    assert echo.parameters["type"] == "object"
    assert await echo.call({"text": "agent"}) == "echo: agent"
    assert (await tools[1].call({})).startswith("Error from MCP tool:")
    assert fake_server.calls[-2] == {"name": "echo", "arguments": {"text": "agent"}}
    auth_headers_seen = {r.headers.get("authorization") for r in fake_server.requests}
    assert "Bearer tok-agent-0000" in auth_headers_seen
