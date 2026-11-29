"""TEST-ONLY in-process fake MCP server (an ``httpx.MockTransport`` handler)."""

import json
from dataclasses import dataclass, field
from typing import Any

import httpx

SESSION_ID = "fake-session-123"


@dataclass
class FakeMcpServer:
    """Speaks enough streamable-HTTP MCP to exercise the client.

    ``sse`` answers with ``text/event-stream``; tools are paginated two per page.
    """

    sse: bool = False
    protocol_version: str = "2025-06-18"
    tools: list[dict[str, Any]] = field(
        default_factory=lambda: [
            {
                "name": "echo",
                "description": "Echo the text back",
                "inputSchema": {
                    "type": "object",
                    "properties": {"text": {"type": "string"}},
                    "required": ["text"],
                },
            },
            {"name": "fail", "description": "Always fails", "inputSchema": {"type": "object"}},
            {"name": "weird name!", "description": "", "inputSchema": {"type": "object"}},
        ]
    )
    requests: list[httpx.Request] = field(default_factory=list)
    calls: list[dict[str, Any]] = field(default_factory=list)
    deleted: bool = False

    def transport(self) -> httpx.MockTransport:
        """A transport routing every request to this server."""
        return httpx.MockTransport(self.handle)

    def _reply(
        self, message: dict[str, Any], headers: dict[str, str] | None = None
    ) -> httpx.Response:
        if self.sse:
            body = f"event: message\ndata: {json.dumps(message)}\n\n"
            return httpx.Response(
                200,
                content=": keepalive\n\n" + body,
                headers={"content-type": "text/event-stream", **(headers or {})},
            )
        return httpx.Response(200, json=message, headers=headers)

    def handle(self, request: httpx.Request) -> httpx.Response:
        """Dispatch one HTTP request."""
        self.requests.append(request)
        if request.method == "DELETE":
            self.deleted = True
            return httpx.Response(200)
        message = json.loads(request.content)
        method = message.get("method")
        if method == "initialize":
            result = {
                "protocolVersion": self.protocol_version,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "fake", "version": "1"},
            }
            return self._reply(
                {"jsonrpc": "2.0", "id": message["id"], "result": result},
                {"Mcp-Session-Id": SESSION_ID},
            )
        assert request.headers.get("mcp-session-id") == SESSION_ID
        assert request.headers.get("mcp-protocol-version") == self.protocol_version
        if "id" not in message:
            return httpx.Response(202)
        if method == "tools/list":
            cursor = int((message.get("params") or {}).get("cursor") or 0)
            page = self.tools[cursor : cursor + 2]
            result = {"tools": page}
            if cursor + 2 < len(self.tools):
                result["nextCursor"] = str(cursor + 2)
            return self._reply({"jsonrpc": "2.0", "id": message["id"], "result": result})
        if method == "tools/call":
            params = message["params"]
            self.calls.append(params)
            if params["name"] == "fail":
                result = {"content": [{"type": "text", "text": "boom"}], "isError": True}
            elif params["name"] == "echo":
                text = str(params["arguments"].get("text", ""))
                result = {"content": [{"type": "text", "text": f"echo: {text}"}], "isError": False}
            else:
                return self._reply(
                    {
                        "jsonrpc": "2.0",
                        "id": message["id"],
                        "error": {"code": -32602, "message": "Unknown tool"},
                    }
                )
            return self._reply({"jsonrpc": "2.0", "id": message["id"], "result": result})
        return self._reply(
            {"jsonrpc": "2.0", "id": message["id"], "error": {"code": -32601, "message": "nope"}}
        )
