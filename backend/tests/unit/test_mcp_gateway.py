"""Tool rows for MCP servers: sync after discovery, and calls through the registry."""

import uuid
from types import SimpleNamespace

import pytest

from shared.models.tool import MCPServer, Tool, ToolStatus, ToolType
from shared.services import mcp_gateway
from shared.services.mcp_client import MCPConfigError, MCPToolError


class FakeSession:
    def __init__(self, tools=(), server=None):
        self.tools = list(tools)
        self.server = server
        self.added = []

    async def execute(self, _query):
        tools = self.tools
        return SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: tools))

    def add(self, obj):
        self.added.append(obj)

    async def get(self, _model, _id):
        return self.server


def _server(**kw):
    defaults = dict(
        id=uuid.uuid4(), name="calc", base_url="http://mcp.local/mcp", protocol="streamable-http",
        auth_config={}, env_vars={}, created_by=None, updated_by=None,
        total_requests=0, successful_requests=0, failed_requests=0, error_count=0,
        average_response_time=0.0, success_rate=100.0, last_error=None,
    )
    defaults.update(kw)
    return MCPServer(**defaults)


async def test_sync_creates_updates_and_retires_tools():
    server = _server()
    kept = Tool(name="calc_add", tool_type=ToolType.MCP_SERVER, mcp_server_id=server.id,
                mcp_tool_name="add", description="old", status=ToolStatus.ACTIVE)
    gone = Tool(name="calc_old", tool_type=ToolType.MCP_SERVER, mcp_server_id=server.id,
                mcp_tool_name="old", status=ToolStatus.ACTIVE)
    session = FakeSession([kept, gone])

    await mcp_gateway.sync_discovered_tools(session, server, [
        {"name": "add", "description": "Add two numbers", "input_schema": {"type": "object", "properties": {"a": {}}}},
        {"name": "mul", "description": "Multiply", "input_schema": {}},
    ])

    assert kept.description == "Add two numbers"
    assert kept.input_schema["properties"] == {"a": {}}
    assert gone.status == ToolStatus.INACTIVE
    [new] = session.added
    assert new.name == "calc_mul"
    assert new.mcp_tool_name == "mul"
    assert new.mcp_server_id == server.id
    assert new.tool_type == ToolType.MCP_SERVER
    assert new.status == ToolStatus.ACTIVE
    assert new.input_schema == {"type": "object", "properties": {}}


async def test_call_mcp_tool_records_success(monkeypatch):
    server = _server(auth_config={"type": "bearer", "token": "t"})
    tool = Tool(name="calc_add", mcp_server_id=server.id, mcp_tool_name="add")
    seen = {}

    async def fake_call(config, name, args):
        seen.update(config=config, name=name, args=args)
        return {"content": "3"}

    monkeypatch.setattr(mcp_gateway.mcp_client, "call_tool", fake_call)
    out = await mcp_gateway.call_mcp_tool(FakeSession(server=server), tool, {"a": 1, "b": 2})

    assert out == {"content": "3"}
    assert seen["name"] == "add"
    assert seen["config"].headers == {"Authorization": "Bearer t"}
    assert (server.total_requests, server.successful_requests, server.failed_requests) == (1, 1, 0)


async def test_call_mcp_tool_records_failure(monkeypatch):
    server = _server()
    tool = Tool(name="calc_add", mcp_server_id=server.id, mcp_tool_name="add")

    async def fake_call(config, name, args):
        raise MCPToolError("bad input")

    monkeypatch.setattr(mcp_gateway.mcp_client, "call_tool", fake_call)
    with pytest.raises(MCPToolError):
        await mcp_gateway.call_mcp_tool(FakeSession(server=server), tool, {})

    assert (server.total_requests, server.failed_requests, server.error_count) == (1, 1, 1)
    assert server.last_error == "bad input"
    assert server.success_rate == 0.0


async def test_call_mcp_tool_needs_a_server():
    tool = Tool(name="orphan", mcp_server_id=uuid.uuid4(), mcp_tool_name="x")
    with pytest.raises(MCPConfigError):
        await mcp_gateway.call_mcp_tool(FakeSession(server=None), tool, {})
