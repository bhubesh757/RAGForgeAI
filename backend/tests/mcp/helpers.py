"""TEST-ONLY helpers for MCP server/client tests."""

import itertools
import json
from typing import Any

import httpx

from tests.api.helpers import API
from tests.knowledge_bases.helpers import create_kb, upload_ok

MCP_URL = f"{API}/mcp"
HANDBOOK = (
    b"Employee handbook. Vacation policy: every employee receives 25 vacation days per year.\n"
    b"Remote work is allowed on Fridays. The office code word is aurora.\n"
)
_ids = itertools.count(1)


def rpc(method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """A JSON-RPC request with a fresh id."""
    message: dict[str, Any] = {"jsonrpc": "2.0", "id": next(_ids), "method": method}
    if params is not None:
        message["params"] = params
    return message


async def mcp_call(
    client: httpx.AsyncClient, token: str, method: str, params: dict[str, Any] | None = None
) -> dict[str, Any]:
    """POST one request to the MCP endpoint and return the JSON-RPC response."""
    response = await client.post(
        MCP_URL,
        json=rpc(method, params),
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
    )
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


async def call_tool(
    client: httpx.AsyncClient, token: str, name: str, arguments: dict[str, Any] | None = None
) -> tuple[Any, bool]:
    """Call a tool; returns (parsed JSON text or raw text, isError)."""
    body = await mcp_call(client, token, "tools/call", {"name": name, "arguments": arguments or {}})
    result = body["result"]
    [content] = result["content"]
    assert content["type"] == "text"
    try:
        return json.loads(content["text"]), result["isError"]
    except json.JSONDecodeError:
        return content["text"], result["isError"]


async def indexed_kb(
    client: httpx.AsyncClient, headers: dict[str, str], project_id: str, drain_jobs: Any
) -> str:
    """A knowledge base with the handbook ingested; returns its id."""
    kb = await create_kb(client, headers, project_id, name="Handbook")
    await upload_ok(client, headers, project_id, kb["id"], "handbook.txt", HANDBOOK)
    await drain_jobs()
    return str(kb["id"])
