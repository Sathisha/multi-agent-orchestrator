"""MCP client against real SDK servers over Streamable HTTP, SSE and stdio."""

import socket
import sys
import textwrap
import threading
import time
from types import SimpleNamespace

import pytest
import uvicorn
from mcp.server.mcpserver import MCPServer
from starlette.responses import JSONResponse

from shared.services import mcp_client
from shared.services.mcp_client import (
    MCPConfigError,
    MCPServerConfig,
    MCPToolError,
    auth_headers,
    normalize_transport,
)

TOKEN = "test-token"


@pytest.fixture(autouse=True)
def _trust_localhost(monkeypatch):
    # The test servers listen on 127.0.0.1, which the SSRF guard refuses by default.
    monkeypatch.setenv("OUTBOUND_ALLOWED_PRIVATE_HOSTS", "127.0.0.1")


def _build_server() -> MCPServer:
    server = MCPServer("test-server", instructions="Use add for sums.")

    @server.tool(description="Add two numbers")
    def add(a: int, b: int) -> int:
        return a + b

    @server.tool(description="Always fails")
    def broken() -> str:
        raise ValueError("boom")

    @server.resource("note://hello", description="A note")
    def hello() -> str:
        return "hello world"

    @server.prompt(description="Greets someone")
    def greet(name: str) -> str:
        return f"Say hello to {name}"

    return server


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class _RequireBearer:
    """ASGI middleware: 401 unless the expected bearer token is sent."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            headers = dict(scope.get("headers") or [])
            if headers.get(b"authorization") != f"Bearer {TOKEN}".encode():
                await JSONResponse({"error": "unauthorized"}, status_code=401)(scope, receive, send)
                return
        await self.app(scope, receive, send)


@pytest.fixture(scope="module", params=["streamable-http", "sse"])
def http_server(request):
    server = _build_server()
    port = _free_port()
    if request.param == "streamable-http":
        app, path = server.streamable_http_app(), "/mcp"
    else:
        app, path = server.sse_app(), "/sse"
    config = uvicorn.Config(_RequireBearer(app), host="127.0.0.1", port=port, log_level="warning", lifespan="on")
    uv = uvicorn.Server(config)
    thread = threading.Thread(target=uv.run, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not uv.started and time.time() < deadline:
        time.sleep(0.05)
    assert uv.started, "test MCP server did not start"
    yield SimpleNamespace(transport=request.param, url=f"http://127.0.0.1:{port}{path}")
    uv.should_exit = True
    thread.join(timeout=5)


def _row(url, transport, token=TOKEN):
    return SimpleNamespace(
        base_url=url,
        protocol=transport,
        auth_config={"type": "bearer", "token": token},
        env_vars={},
    )


async def test_discover_over_http(http_server):
    config = MCPServerConfig.from_server(_row(http_server.url, http_server.transport))
    result = await mcp_client.discover(config)

    tools = {t["name"]: t for t in result["tools"]}
    assert set(tools) == {"add", "broken"}
    assert tools["add"]["description"] == "Add two numbers"
    assert tools["add"]["input_schema"]["properties"].keys() == {"a", "b"}
    assert [r["uri"] for r in result["resources"]] == ["note://hello"]
    assert [p["name"] for p in result["prompts"]] == ["greet"]
    assert {"tools", "resources", "prompts"} <= set(result["capabilities"])
    assert result["server_info"]["name"] == "test-server"
    assert result["server_info"]["protocol_version"]


async def test_call_tool_and_errors_over_http(http_server):
    config = MCPServerConfig.from_server(_row(http_server.url, http_server.transport))

    output = await mcp_client.call_tool(config, "add", {"a": 2, "b": 3})
    assert output["content"] == "5"
    assert output.get("structured_content") == {"result": 5}

    with pytest.raises(MCPToolError, match="broken"):
        await mcp_client.call_tool(config, "broken", {})


async def test_resources_and_prompts_over_http(http_server):
    config = MCPServerConfig.from_server(_row(http_server.url, http_server.transport))

    resource = await mcp_client.read_resource(config, "note://hello")
    assert resource["contents"][0]["text"] == "hello world"

    prompt = await mcp_client.get_prompt(config, "greet", {"name": "Ada"})
    assert "Ada" in prompt["messages"][0]["content"]["text"]


async def test_wrong_token_is_rejected(http_server):
    config = MCPServerConfig.from_server(_row(http_server.url, http_server.transport, token="wrong"))
    with pytest.raises(Exception):  # noqa: B017 - the 401 surfaces differently per transport
        await mcp_client.discover(config)


STDIO_SERVER = textwrap.dedent(
    """
    import os
    from mcp.server.mcpserver import MCPServer

    server = MCPServer("stdio-server")

    @server.tool(description="Read an env var")
    def env(name: str) -> str:
        return os.environ.get(name, "")

    server.run("stdio")
    """
)


def _stdio_row(tmp_path):
    script = tmp_path / "server.py"
    script.write_text(STDIO_SERVER)
    return SimpleNamespace(
        base_url=f"{sys.executable} {script}",
        protocol="stdio",
        auth_config={},
        env_vars={"GREETING": "hi"},
    )


def _set_stdio(monkeypatch, enabled):
    settings = SimpleNamespace(mcp=SimpleNamespace(stdio_enabled=enabled, timeout_seconds=30.0))
    monkeypatch.setattr(mcp_client, "get_settings", lambda: settings)


async def test_stdio_is_off_by_default(tmp_path, monkeypatch):
    _set_stdio(monkeypatch, False)
    config = MCPServerConfig.from_server(_stdio_row(tmp_path))
    with pytest.raises(MCPConfigError, match="MCP_STDIO_ENABLED"):
        await mcp_client.discover(config)


async def test_stdio_server(tmp_path, monkeypatch):
    _set_stdio(monkeypatch, True)
    config = MCPServerConfig.from_server(_stdio_row(tmp_path))
    assert config.command == sys.executable

    result = await mcp_client.discover(config)
    assert [t["name"] for t in result["tools"]] == ["env"]

    output = await mcp_client.call_tool(config, "env", {"name": "GREETING"})
    assert output["content"] == "hi"


@pytest.mark.parametrize(
    "protocol,expected",
    [(None, "streamable-http"), ("http", "streamable-http"), ("HTTPS", "streamable-http"),
     ("streamable-http", "streamable-http"), ("sse", "sse"), ("stdio", "stdio"), ("ws", "websocket")],
)
def test_normalize_transport(protocol, expected):
    assert normalize_transport(protocol) == expected


def test_unknown_transport_is_rejected():
    with pytest.raises(MCPConfigError):
        normalize_transport("grpc")


def test_auth_headers():
    assert auth_headers({"type": "bearer", "token": "t"}) == {"Authorization": "Bearer t"}
    assert auth_headers({"type": "api_key", "api_key": "k", "key_name": "X-Key"}) == {"X-Key": "k"}
    assert auth_headers({"type": "basic", "username": "u", "password": "p"}) == {"Authorization": "Basic dTpw"}
    assert auth_headers({"headers": {"X-Tenant": "a"}}) == {"X-Tenant": "a"}
    assert auth_headers(None) == {}


async def test_private_address_is_refused(monkeypatch):
    from shared.core.outbound import OutboundURLRejected

    monkeypatch.setenv("OUTBOUND_ALLOWED_PRIVATE_HOSTS", "")
    config = MCPServerConfig(transport="streamable-http", url="http://169.254.169.254/mcp")
    with pytest.raises(OutboundURLRejected):
        await mcp_client.discover(config)


def test_url_must_be_http_or_ws():
    with pytest.raises(MCPConfigError):
        MCPServerConfig.from_server(SimpleNamespace(base_url="file:///etc/passwd", protocol="http", auth_config={}, env_vars={}))


async def test_websocket_bridge(tmp_path):
    """The mcp-bridge relays a stdio server's lines over a WebSocket."""
    import asyncio

    from websockets.asyncio.server import serve

    script = tmp_path / "server.py"
    script.write_text(STDIO_SERVER)

    async def bridge(ws):
        proc = await asyncio.create_subprocess_exec(
            sys.executable, str(script),
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            env={"GREETING": "from-bridge", "PATH": ""},
        )

        async def pump_out():
            while line := await proc.stdout.readline():
                await ws.send(line.decode())

        out = asyncio.create_task(pump_out())
        try:
            async for frame in ws:
                proc.stdin.write(frame.encode() + b"\n")
                await proc.stdin.drain()
        finally:
            out.cancel()
            proc.kill()
            await proc.wait()

    async with serve(bridge, "127.0.0.1", 0) as ws_server:
        port = ws_server.sockets[0].getsockname()[1]
        config = MCPServerConfig.from_server(
            SimpleNamespace(base_url=f"ws://127.0.0.1:{port}/mcp/test", protocol="websocket", auth_config={}, env_vars={})
        )
        output = await mcp_client.call_tool(config, "env", {"name": "GREETING"})
    assert output["content"] == "from-bridge"
