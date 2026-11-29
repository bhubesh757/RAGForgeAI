"""MCP client against an in-process fake server and against RAGForge's own MCP server."""

from collections.abc import Callable

import httpx
import pytest

from app.core.config import Settings
from app.mcp import client as client_module
from app.mcp.client import McpClient, McpClientError
from tests.mcp.fake_server import SESSION_ID, FakeMcpServer

URL = "http://fake-mcp.test/mcp"


@pytest.fixture
def use_transport(monkeypatch: pytest.MonkeyPatch) -> Callable[[httpx.AsyncBaseTransport], None]:
    """Route MCP client traffic to the given transport."""

    def _use(transport: httpx.AsyncBaseTransport) -> None:
        monkeypatch.setattr(client_module, "transport_factory", lambda: transport)

    return _use


@pytest.mark.parametrize("sse", [False, True])
async def test_handshake_list_and_call(
    settings: Settings, use_transport: Callable[[httpx.AsyncBaseTransport], None], sse: bool
) -> None:
    server = FakeMcpServer(sse=sse)
    use_transport(server.transport())
    async with McpClient(URL, settings, {"Authorization": "Bearer secret-token"}) as mcp:
        assert mcp.server_info["name"] == "fake"
        tools = await mcp.list_tools()
        assert [tool.name for tool in tools] == ["echo", "fail", "weird name!"]
        assert tools[0].input_schema["required"] == ["text"]
        echo = await mcp.call_tool("echo", {"text": "hi"})
        assert echo.is_error is False
        assert echo.text() == "echo: hi"
        failed = await mcp.call_tool("fail", {})
        assert failed.is_error is True
        assert failed.text() == "boom"
        with pytest.raises(McpClientError, match="Unknown tool"):
            await mcp.call_tool("missing", {})
    assert server.deleted is True
    initialize, initialized = server.requests[0], server.requests[1]
    assert "mcp-session-id" not in initialize.headers
    assert initialize.headers["authorization"] == "Bearer secret-token"
    assert "text/event-stream" in initialize.headers["accept"]
    assert initialized.headers["mcp-session-id"] == SESSION_ID
    assert b"notifications/initialized" in initialized.content


async def test_unsupported_protocol_version(
    settings: Settings, use_transport: Callable[[httpx.AsyncBaseTransport], None]
) -> None:
    use_transport(FakeMcpServer(protocol_version="1999-01-01").transport())
    with pytest.raises(McpClientError, match="protocol version"):
        async with McpClient(URL, settings):
            pass


async def test_http_errors_redirects_and_size_cap(
    settings: Settings,
    use_transport: Callable[[httpx.AsyncBaseTransport], None],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_transport(httpx.MockTransport(lambda _: httpx.Response(500, text="oops")))
    with pytest.raises(McpClientError, match="HTTP 500"):
        async with McpClient(URL, settings):
            pass

    redirect = httpx.MockTransport(
        lambda _: httpx.Response(307, headers={"Location": "http://169.254.169.254/"})
    )
    use_transport(redirect)
    with pytest.raises(McpClientError, match="HTTP 307"):
        async with McpClient(URL, settings):
            pass

    use_transport(httpx.MockTransport(lambda _: httpx.Response(200, content=b"x" * 5000)))
    monkeypatch.setattr(settings, "mcp_client_max_response_bytes", 1024)
    with pytest.raises(McpClientError, match="size limit"):
        async with McpClient(URL, settings):
            pass

    def _timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    use_transport(httpx.MockTransport(_timeout))
    with pytest.raises(McpClientError, match="timed out"):
        async with McpClient(URL, settings):
            pass

    use_transport(httpx.MockTransport(lambda _: httpx.Response(200, content=b"not json")))
    with pytest.raises(McpClientError, match="invalid JSON"):
        async with McpClient(URL, settings):
            pass


async def test_ssrf_guard_runs_before_connecting(
    settings: Settings,
    use_transport: Callable[[httpx.AsyncBaseTransport], None],
) -> None:
    server = FakeMcpServer()
    use_transport(server.transport())
    with pytest.raises(Exception, match="metadata"):
        async with McpClient("http://169.254.169.254/mcp", settings):
            pass
    with pytest.raises(Exception, match="http or https"):
        async with McpClient("file:///etc/passwd", settings):
            pass
    assert server.requests == []
