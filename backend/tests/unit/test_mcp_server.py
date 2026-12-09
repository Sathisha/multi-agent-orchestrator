"""The MCP server that exposes agents and chains, driven by a real MCP client."""

import contextlib
import socket
import threading
import time
import uuid
from types import SimpleNamespace

import pytest
import uvicorn
from starlette.applications import Starlette
from starlette.routing import Mount

from shared.models.chain import ChainExecutionStatus
from shared.services import agent_executor, mcp_client, mcp_server
from shared.services.mcp_client import MCPServerConfig, MCPToolError

AGENT = SimpleNamespace(id=uuid.uuid4(), name="Support Bot", description="Answers support questions")
TWIN = SimpleNamespace(id=uuid.uuid4(), name="support-bot", description=None)
CHAIN = SimpleNamespace(
    id=uuid.uuid4(), name="Nightly report", description="Builds the report",
    input_schema={"type": "object", "properties": {"day": {"type": "string"}}, "required": ["day"]},
)

KEYS = {
    "full": mcp_server.Caller(uuid.uuid4(), {"agent.execute", "workflow.execute"}),
    "agents-only": mcp_server.Caller(uuid.uuid4(), {"agent.execute", "workflow.execute"}, key_permissions={"agent.execute"}),
    "viewer": mcp_server.Caller(uuid.uuid4(), {"agent.view"}),
}
RUNS = []


async def fake_resolver(key):
    return KEYS.get(key)


@contextlib.asynccontextmanager
async def fake_db_session():
    yield SimpleNamespace()


class FakeExecutor:
    def __init__(self, session):
        pass

    async def execute_agent(self, agent_id, input_data, config=None, user_id=None):
        RUNS.append((agent_id, input_data, config, user_id))
        if input_data["message"] == "blocked":
            return agent_executor.AgentExecutionResult(
                execution_id="e2", status=agent_executor.ExecutionStatus.BLOCKED,
                error_message="Blocked by guardrails", output_data={"blocked": True},
            )
        return agent_executor.AgentExecutionResult(
            execution_id="e1", status=agent_executor.ExecutionStatus.COMPLETED,
            output_data={"content": f"echo: {input_data['message']}"},
        )


class FakeOrchestrator:
    async def execute_chain(self, session, chain_id, input_data, execution_name=None, user_id=None):
        RUNS.append((chain_id, input_data, execution_name, user_id))
        return SimpleNamespace(id="x1", status=ChainExecutionStatus.COMPLETED,
                               output_data={"report": input_data["day"]}, error_message=None)


@pytest.fixture(autouse=True)
def fakes(monkeypatch):
    monkeypatch.setenv("OUTBOUND_ALLOWED_PRIVATE_HOSTS", "127.0.0.1")
    monkeypatch.setattr(mcp_server, "get_database_session", fake_db_session)

    async def agents(_s):
        return [AGENT, TWIN]

    async def chains(_s):
        return [CHAIN]

    monkeypatch.setattr(mcp_server, "_load_agents", agents)
    monkeypatch.setattr(mcp_server, "_load_chains", chains)
    monkeypatch.setattr(agent_executor, "AgentExecutorService", FakeExecutor)
    import shared.api.v1.endpoints.chains as chains_api
    monkeypatch.setattr(chains_api, "get_chain_orchestrator_service", lambda: FakeOrchestrator())
    RUNS.clear()


@pytest.fixture(scope="module")
def server_url():
    asgi, server = mcp_server.create_app("test", resolver=fake_resolver)

    @contextlib.asynccontextmanager
    async def lifespan(_app):
        async with server.session_manager.run():
            yield

    app = Starlette(routes=[Mount("/mcp", app=asgi)], lifespan=lifespan)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    uv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=uv.run, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not uv.started and time.time() < deadline:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}/mcp/"
    uv.should_exit = True
    thread.join(timeout=5)


def _config(url, key):
    return MCPServerConfig(transport="streamable-http", url=url, headers={"Authorization": f"Bearer {key}"})


async def test_lists_agents_and_chains(server_url):
    result = await mcp_client.discover(_config(server_url, "full"))
    tools = {t["name"]: t for t in result["tools"]}

    twin_suffix = mcp_server._suffix(TWIN.id)
    agent_suffix = mcp_server._suffix(AGENT.id)
    assert set(tools) == {f"agent_support_bot_{agent_suffix}", f"agent_support_bot_{twin_suffix}", "chain_nightly_report"}
    agent_tool = tools[f"agent_support_bot_{agent_suffix}"]
    assert agent_tool["description"] == "Answers support questions"
    assert agent_tool["input_schema"]["required"] == ["message"]
    assert tools["chain_nightly_report"]["input_schema"]["required"] == ["day"]
    assert result["server_info"]["name"] == "multi-agent-orchestrator"
    assert result["server_info"]["protocol_version"] == "2026-07-28"


async def test_runs_an_agent_through_the_executor(server_url):
    tools = await mcp_client.discover(_config(server_url, "full"))
    name = next(t["name"] for t in tools["tools"] if mcp_server._suffix(AGENT.id) in t["name"])

    output = await mcp_client.call_tool(_config(server_url, "full"), name, {"message": "hi", "session_id": "s1"})

    assert output["content"] == "echo: hi"
    assert output["structured_content"] == {"execution_id": "e1", "status": "completed"}
    assert RUNS == [(str(AGENT.id), {"message": "hi"}, {"session_id": "s1"}, str(KEYS["full"].user_id))]


async def test_blocked_run_is_a_tool_error(server_url):
    tools = await mcp_client.discover(_config(server_url, "full"))
    name = next(t["name"] for t in tools["tools"] if t["name"].startswith("agent_"))
    with pytest.raises(MCPToolError, match="Blocked by guardrails"):
        await mcp_client.call_tool(_config(server_url, "full"), name, {"message": "blocked"})


async def test_runs_a_chain(server_url):
    output = await mcp_client.call_tool(_config(server_url, "full"), "chain_nightly_report", {"day": "monday"})
    assert output["structured_content"]["output"] == {"report": "monday"}
    assert RUNS[0][0] == CHAIN.id
    assert RUNS[0][3] == KEYS["full"].user_id


async def test_key_permissions_narrow_the_catalog(server_url):
    result = await mcp_client.discover(_config(server_url, "agents-only"))
    assert all(t["name"].startswith("agent_") for t in result["tools"])
    with pytest.raises(MCPToolError, match="Unknown tool"):
        await mcp_client.call_tool(_config(server_url, "agents-only"), "chain_nightly_report", {"day": "x"})
    assert RUNS == []


async def test_caller_without_execute_sees_nothing(server_url):
    result = await mcp_client.discover(_config(server_url, "viewer"))
    assert result["tools"] == []


@pytest.mark.parametrize("key", [None, "wrong"])
async def test_requests_without_a_valid_key_are_refused(server_url, key):
    import httpx

    headers = {"Authorization": f"Bearer {key}"} if key else {}
    async with httpx.AsyncClient() as http:
        response = await http.post(server_url, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, headers=headers)
    assert response.status_code == 401
    assert response.headers["www-authenticate"].startswith("Bearer")


def test_tool_names_are_stable_and_unique():
    a, b = uuid.uuid4(), uuid.uuid4()
    assert mcp_server.tool_names("agent", [(a, "Writer")]) == {"agent_writer": a}
    names = mcp_server.tool_names("agent", [(a, "Writer!"), (b, "writer")])
    assert len(names) == 2 and set(names.values()) == {a, b}
    assert mcp_server.tool_names("chain", [(a, "")]) == {"chain_unnamed": a}


def test_x_api_key_header_is_accepted():
    assert mcp_server._api_key_from({b"x-api-key": b"k1"}) == "k1"
    assert mcp_server._api_key_from({b"authorization": b"Bearer k2"}) == "k2"
    assert mcp_server._api_key_from({b"authorization": b"Basic abc"}) is None
