"""RAGForge MCP server: JSON-RPC handshake, tools/list, tools/call and error handling."""

from typing import Any

import httpx
import pytest

from tests.api.helpers import API, create_project, linear_graph_json
from tests.api_keys.helpers import bearer, create_api_key, create_deployment, create_versioned_flow
from tests.conftest import RegisterUser
from tests.mcp.helpers import MCP_URL, call_tool, indexed_kb, mcp_call, rpc

pytestmark = pytest.mark.integration

TOOL_NAMES = {
    "list_knowledge_bases",
    "search_knowledge_base",
    "ask",
    "list_deployments",
    "invoke_deployment",
}


async def _project_key(
    client: httpx.AsyncClient, headers: dict[str, str], scopes: list[str] | None = None
) -> tuple[str, str]:
    pid = await create_project(client, headers)
    _, token = await create_api_key(client, headers, pid, scopes=scopes)
    return pid, token


async def test_initialize_negotiates_protocol_version(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    _, token = await _project_key(client, auth_headers)
    for requested, expected in [
        ("2025-06-18", "2025-06-18"),
        ("2025-03-26", "2025-03-26"),
        ("2099-01-01", "2025-06-18"),
    ]:
        body = await mcp_call(
            client,
            token,
            "initialize",
            {
                "protocolVersion": requested,
                "capabilities": {},
                "clientInfo": {"name": "pytest", "version": "1"},
            },
        )
        assert body["jsonrpc"] == "2.0"
        result = body["result"]
        assert result["protocolVersion"] == expected
        assert result["capabilities"]["tools"] == {"listChanged": False}
        assert result["serverInfo"]["name"] == "ragforge"

    notification = await client.post(
        MCP_URL,
        json={"jsonrpc": "2.0", "method": "notifications/initialized"},
        headers=bearer(token),
    )
    assert notification.status_code == 202
    assert notification.content == b""
    assert (await mcp_call(client, token, "ping"))["result"] == {}


async def test_tools_list(client: httpx.AsyncClient, auth_headers: dict[str, str]) -> None:
    _, token = await _project_key(client, auth_headers)
    body = await mcp_call(client, token, "tools/list", {})
    tools = body["result"]["tools"]
    assert {tool["name"] for tool in tools} == TOOL_NAMES
    for tool in tools:
        assert tool["description"]
        assert tool["inputSchema"]["type"] == "object"
    search = next(tool for tool in tools if tool["name"] == "search_knowledge_base")
    assert set(search["inputSchema"]["required"]) == {"knowledge_base_id", "query"}


async def test_protocol_errors(client: httpx.AsyncClient, auth_headers: dict[str, str]) -> None:
    _, token = await _project_key(client, auth_headers)
    headers = {**bearer(token), "Content-Type": "application/json"}

    parse = await client.post(MCP_URL, content=b"{not json", headers=headers)
    assert parse.status_code == 400
    assert parse.json()["error"]["code"] == -32700

    invalid = await client.post(MCP_URL, json={"id": 1, "method": "ping"}, headers=headers)
    assert invalid.json()["error"]["code"] == -32600

    unknown_method = await mcp_call(client, token, "resources/list")
    assert unknown_method["error"]["code"] == -32601

    unknown_tool = await mcp_call(client, token, "tools/call", {"name": "nope", "arguments": {}})
    assert unknown_tool["error"]["code"] == -32602

    bad_params = await client.post(
        MCP_URL,
        json={"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": [1]},
        headers=headers,
    )
    assert bad_params.json() == {
        "jsonrpc": "2.0",
        "id": 7,
        "error": {"code": -32602, "message": "'params' must be an object"},
    }

    bad_version = await client.post(
        MCP_URL, json=rpc("ping"), headers={**headers, "MCP-Protocol-Version": "1999-01-01"}
    )
    assert bad_version.status_code == 400
    good_version = await client.post(
        MCP_URL, json=rpc("ping"), headers={**headers, "MCP-Protocol-Version": "2025-06-18"}
    )
    assert good_version.status_code == 200

    batch = await client.post(
        MCP_URL,
        json=[rpc("ping"), {"jsonrpc": "2.0", "method": "notifications/initialized"}, rpc("ping")],
        headers=headers,
    )
    assert batch.status_code == 200
    assert [item["result"] for item in batch.json()] == [{}, {}]

    assert (await client.get(MCP_URL, headers=headers)).status_code == 405
    assert (await client.delete(MCP_URL, headers=headers)).status_code == 405


async def test_auth(client: httpx.AsyncClient, auth_headers: dict[str, str]) -> None:
    pid, invoke_only = await _project_key(client, auth_headers, scopes=["invoke"])
    assert (await client.post(MCP_URL, json=rpc("ping"))).status_code == 401
    assert (await client.post(MCP_URL, json=rpc("ping"), headers=auth_headers)).status_code == 401
    wrong_scope = await client.post(MCP_URL, json=rpc("ping"), headers=bearer(invoke_only))
    assert wrong_scope.status_code == 403
    key, token = await create_api_key(client, auth_headers, pid, scopes=["mcp"])
    await client.delete(f"{API}/projects/{pid}/api-keys/{key['id']}", headers=auth_headers)
    assert (await client.post(MCP_URL, json=rpc("ping"), headers=bearer(token))).status_code == 401


async def test_knowledge_tools_and_ask(
    client: httpx.AsyncClient, auth_headers: dict[str, str], drain_jobs: Any
) -> None:
    pid, token = await _project_key(client, auth_headers)
    kb_id = await indexed_kb(client, auth_headers, pid, drain_jobs)

    listing, is_error = await call_tool(client, token, "list_knowledge_bases")
    assert not is_error
    assert listing["knowledge_bases"] == [
        {"id": kb_id, "name": "Handbook", "description": "", "indexed_documents": 1}
    ]

    search, is_error = await call_tool(
        client,
        token,
        "search_knowledge_base",
        {"knowledge_base_id": kb_id, "query": "vacation days", "top_k": 2},
    )
    assert not is_error
    assert search["results"]
    assert "vacation" in search["results"][0]["content"]

    answer, is_error = await call_tool(
        client, token, "ask", {"question": "How many vacation days do employees get?"}
    )
    assert not is_error, answer
    assert answer["knowledge_base_id"] == kb_id
    assert answer["answer"]
    assert answer["citations"]
    assert answer["citations"][0]["document_name"] == "handbook.txt"
    run = await client.get(f"{API}/projects/{pid}/runs/{answer['run_id']}", headers=auth_headers)
    assert run.status_code == 200
    assert run.json()["status"] == "succeeded"
    assert run.json()["source"] == "playground"


async def test_tool_errors_are_reported_as_results(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    register_user: RegisterUser,
    drain_jobs: Any,
) -> None:
    _, token = await _project_key(client, auth_headers)
    missing_args, is_error = await call_tool(client, token, "search_knowledge_base", {})
    assert is_error
    assert "Invalid arguments" in missing_args
    _, is_error = await call_tool(client, token, "list_knowledge_bases", {"x": 1})
    assert is_error
    no_kb, is_error = await call_tool(client, token, "ask", {"question": "anything?"})
    assert is_error
    assert "no knowledge bases" in no_kb

    # Another tenant's knowledge base is invisible.
    other = await register_user(email="other-mcp@example.com")
    other_pid = await create_project(client, other)
    other_kb = await indexed_kb(client, other, other_pid, drain_jobs)
    foreign, is_error = await call_tool(
        client, token, "search_knowledge_base", {"knowledge_base_id": other_kb, "query": "code"}
    )
    assert is_error
    assert "not found" in foreign.lower()
    _, is_error = await call_tool(
        client, token, "ask", {"question": "code word?", "knowledge_base_id": other_kb}
    )
    assert is_error


async def test_deployment_tools(
    client: httpx.AsyncClient, auth_headers: dict[str, str], register_user: RegisterUser
) -> None:
    pid, token = await _project_key(client, auth_headers)
    graph = linear_graph_json(
        [{"id": "t", "type": "core.text_transform", "config": {"operation": "uppercase"}}]
    )
    flow_id, _ = await create_versioned_flow(client, auth_headers, pid, graph)
    await create_deployment(client, auth_headers, pid, flow_id, slug="mcp-upper")

    listing, is_error = await call_tool(client, token, "list_deployments")
    assert not is_error
    [item] = listing["deployments"]
    assert item["slug"] == "mcp-upper"
    assert item["inputs"] == [{"id": "in", "name": "q"}]
    assert item["invoke_url"].endswith("/api/v1/public/deployments/mcp-upper/invoke")

    result, is_error = await call_tool(
        client, token, "invoke_deployment", {"slug": "mcp-upper", "inputs": {"q": "mcp"}}
    )
    assert not is_error
    assert result["status"] == "succeeded"
    assert result["outputs"] == {"out": "MCP"}

    other = await register_user(email="other-dep-mcp@example.com")
    other_pid = await create_project(client, other)
    other_flow, _ = await create_versioned_flow(client, other, other_pid, graph)
    await create_deployment(client, other, other_pid, other_flow, slug="foreign-dep")
    foreign, is_error = await call_tool(
        client, token, "invoke_deployment", {"slug": "foreign-dep", "inputs": {"q": "x"}}
    )
    assert is_error
    assert "not found" in foreign.lower()


async def test_connection_endpoint(
    client: httpx.AsyncClient, auth_headers: dict[str, str], register_user: RegisterUser
) -> None:
    pid = await create_project(client, auth_headers)
    response = await client.get(f"{API}/projects/{pid}/mcp/connection", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["url"] == "http://test/api/v1/mcp"
    assert (
        "claude mcp add --transport http ragforge http://test/api/v1/mcp"
        in body["claude_code_command"]
    )
    assert body["claude_desktop_config"]["mcpServers"]["ragforge"]["args"][2] == body["url"]
    other = await register_user(email="conn-other@example.com")
    assert (
        await client.get(f"{API}/projects/{pid}/mcp/connection", headers=other)
    ).status_code == 404


async def test_connection_uses_public_base_url(
    client: httpx.AsyncClient, auth_headers: dict[str, str], settings: Any, monkeypatch: Any
) -> None:
    monkeypatch.setattr(settings, "public_api_base_url", "https://ragforge.example.com/")
    pid = await create_project(client, auth_headers)
    body = (await client.get(f"{API}/projects/{pid}/mcp/connection", headers=auth_headers)).json()
    assert body["url"] == "https://ragforge.example.com/api/v1/mcp"
