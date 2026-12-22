"""Runs interrupted by a backend restart carry on (shared/services/run_recovery.py)."""

import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from shared.config.settings import get_settings
from shared.database.connection import Base
from shared.models.agent import Agent, AgentExecution, AgentStatus, AgentType
from shared.models.chain import Chain, ChainEdge, ChainExecution, ChainNode, ChainNodeType, ChainStatus
from shared.models.chat import ChatMessage, ChatSession
from shared.models.run_checkpoint import RunCheckpoint
from shared.models.tool_approval import arguments_hash
from shared.services import run_recovery
from shared.services.agent_executor import AgentExecutorService
from shared.services.agent_runtime import INTERRUPTED_CALL, AgentRuntime
from shared.services.chain_orchestrator import ChainExecutionError, ChainOrchestratorService
from shared.services.llm_providers.base import LLMMessage, LLMResponse, LLMUsage
from shared.services.llm_providers.tools import ToolCall, ToolDefinition
from shared.services.tool_approval import ToolGate

SEND = ToolDefinition(
    name="send", description="Send a mail",
    input_schema={"type": "object", "properties": {"to": {"type": "string"}}},
)


def _response(content="", calls=None):
    return LLMResponse(
        content=content, model="test-model", provider="openai", response_time_ms=1, tool_calls=calls or [],
        usage=LLMUsage(prompt_tokens=8, completion_tokens=2, total_tokens=10),
        finish_reason="tool_calls" if calls else "stop",
    )


class World:
    """The outside: what the tool and the model did, and where they hang."""

    def __init__(self):
        self.sent = []
        self.model_calls = []
        self.hang_on = None  # ("tool", recipient) or ("model", text in the last message)
        self.reached = asyncio.Event()

    async def maybe_hang(self, kind, value):
        if self.hang_on and self.hang_on[0] == kind and self.hang_on[1] in value:
            self.reached.set()
            await asyncio.Event().wait()


world: World = None


class FakeRegistry:
    def __init__(self, *args, **kwargs):
        self.tool = SimpleNamespace(
            id=uuid.uuid4(), name="send", description="Send a mail", requires_approval=False,
            input_schema=SEND.input_schema, tool_type="custom",
        )

    async def list_tools(self, **kwargs):
        return [self.tool]

    async def execute_tool(self, user_id, tool_id, inputs, context=None, timeout_override=None):
        world.sent.append(inputs["to"])
        await world.maybe_hang("tool", inputs["to"])
        return {"status": "success", "outputs": {"sent": inputs["to"], "raw": "nul\x00byte"}}


class FakeLLM:
    """Sends a mail to ann, then to bob, then reports what the tool said."""

    async def generate(self, messages, agent_config, tools=None, tool_choice=None, credentials=None):
        results = [m.content for m in messages if m.role == "tool"]
        world.model_calls.append(messages[-1].content)
        await world.maybe_hang("model", messages[-1].content)
        if len(results) < 2:
            to = ["ann", "bob"][len(results)]
            return _response(calls=[ToolCall(id=f"c-{to}", name="send", arguments={"to": to})])
        return _response("Results: " + " | ".join(results))

    async def generate_response(self, messages, *args, **kwargs):
        text = messages[-1]["content"]
        world.model_calls.append(text)
        await world.maybe_hang("model", text)
        return _response(f"echo({text})")


@pytest.fixture
async def async_engine(tmp_path):
    """A file, not conftest's shared in-memory connection: parallel branches
    and a second "process" need transactions of their own."""
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path}/test.db", poolclass=NullPool,
                                 connect_args={"timeout": 30})
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
def factory(async_engine):
    return lambda: AsyncSession(async_engine, expire_on_commit=False, autoflush=False)


@pytest.fixture(autouse=True)
def env(factory):
    global world
    world = World()
    run_recovery._held.clear()
    with patch("shared.services.tool_executor.ToolRegistryService", FakeRegistry), \
         patch("shared.services.agent_executor.LLMService", FakeLLM), \
         patch("shared.services.agent_executor.AsyncSessionLocal", factory), \
         patch("shared.services.agent_executor.AgentExecutorService._create_memory_service",
               AsyncMock(return_value=None)):
        yield
    run_recovery._held.clear()


async def _agent(session, tools=(), name="Agent"):
    agent = Agent(
        name=name, type=AgentType.CONVERSATIONAL, status=AgentStatus.ACTIVE, available_tools=list(tools),
        config={"llm_provider": "openai", "model_name": "gpt-4o", "memory_enabled": False}, system_prompt="Help.",
    )
    session.add(agent)
    await session.commit()
    return agent


async def _chain(session, nodes, edges):
    """nodes: {id: agent or node type}, edges: (source, target[, condition])."""
    chain = Chain(name="Flow", status=ChainStatus.ACTIVE)
    session.add(chain)
    await session.flush()
    for node_id, what in nodes.items():
        is_agent = isinstance(what, Agent)
        session.add(ChainNode(
            chain_id=chain.id, node_id=node_id, label=node_id, config={},
            node_type=ChainNodeType.AGENT if is_agent else what, agent_id=what.id if is_agent else None,
        ))
    for source, target, *condition in edges:
        session.add(ChainEdge(chain_id=chain.id, edge_id=f"{source}-{target}", source_node_id=source,
                              target_node_id=target, condition=condition[0] if condition else None))
    await session.commit()
    return chain


async def _start_agent(factory, tools=("send",)):
    async with factory() as session:
        agent = await _agent(session, tools)
        return await AgentExecutorService(session).start_agent_execution(str(agent.id), {"message": "go"})


async def _start_chain(factory, chain_id, **kwargs):
    async def run():
        async with factory() as session:
            await ChainOrchestratorService(session_maker=factory).execute_chain(
                session, chain_id, {"message": "go"}, **kwargs)
    return asyncio.create_task(run())


async def _crash(factory):
    """The process dies once the run reaches the hanging call: its tasks stop
    where they are, nothing is cleaned up, and later the lease expires."""
    await asyncio.wait_for(world.reached.wait(), 5)
    current = asyncio.current_task()
    for task in asyncio.all_tasks() - {current}:
        task.cancel()
    await asyncio.sleep(0.05)
    run_recovery._held.clear()
    world.hang_on = None
    async with factory() as session:
        await session.execute(update(RunCheckpoint).values(
            heartbeat_at=datetime.now(timezone.utc) - timedelta(seconds=run_recovery.LEASE_SECONDS + 1)))
        await session.commit()


async def _recover(factory):
    tasks = await run_recovery.recover_interrupted_runs(factory)
    if tasks:
        await asyncio.wait_for(asyncio.gather(*tasks), 5)
    return len(tasks)


async def _get(factory, model, run_id):
    async with factory() as session:
        return await session.get(model, uuid.UUID(str(run_id)))


async def _only(factory, model):
    async with factory() as session:
        return (await session.execute(select(model))).scalars().one()


async def _checkpoints(factory):
    async with factory() as session:
        return (await session.execute(select(func.count()).select_from(RunCheckpoint))).scalar_one()


# ------------------------------------------------------------------ tool loop


async def _allow(text, call):
    return text


async def test_loop_saves_around_every_tool_call():
    saved = []

    async def save(checkpoint):
        saved.append((checkpoint["in_flight"], [c["id"] for c in checkpoint["pending_calls"]],
                      len(checkpoint["executions"])))

    responses = [_response(calls=[ToolCall(id="1", name="send", arguments={"to": "a"}),
                                  ToolCall(id="2", name="send", arguments={"to": "b"})]), _response("ok")]
    await AgentRuntime().run_tool_loop(
        [LLMMessage(role="user", content="go")], [SEND], AsyncMock(side_effect=responses),
        AsyncMock(return_value={"status": "success"}), _allow, save=save,
    )
    assert saved == [(True, ["1", "2"], 0), (True, ["2"], 1), (False, [], 2)]


async def test_a_failed_save_stops_the_loop_before_the_tool_runs():
    run_tool = AsyncMock()
    with pytest.raises(run_recovery.RunLeaseLost):
        await AgentRuntime().run_tool_loop(
            [], [SEND], AsyncMock(return_value=_response(calls=[ToolCall(id="1", name="send", arguments={})])),
            run_tool, _allow, save=AsyncMock(side_effect=run_recovery.RunLeaseLost()),
        )
    run_tool.assert_not_awaited()


async def test_an_approved_call_that_was_interrupted_is_not_run_again():
    approval = SimpleNamespace(id=uuid.uuid4(), status="approved", decided_by=None, decision_reason=None,
                               executed_at=None, result=None)
    session = SimpleNamespace(commit=AsyncMock())
    gate = ToolGate(session, {("send", arguments_hash({"to": "ann"})): approval})
    tool = SimpleNamespace(id=uuid.uuid4(), name="send")

    with pytest.raises(asyncio.CancelledError):
        await gate.run(tool, {"to": "ann"}, AsyncMock(side_effect=asyncio.CancelledError()))
    execute = AsyncMock()
    assert await gate.run(tool, {"to": "ann"}, execute) == INTERRUPTED_CALL
    execute.assert_not_awaited()


# ------------------------------------------------------------------ agent runs


async def test_agent_run_interrupted_in_a_model_call_keeps_its_tool_results(factory):
    world.hang_on = ("model", "bob")  # after both mails went out
    run_id = await _start_agent(factory)
    await _crash(factory)
    assert (await _get(factory, AgentExecution, run_id)).status == "running"

    assert await _recover(factory) == 1

    run = await _get(factory, AgentExecution, run_id)
    assert run.status == "completed"
    assert world.sent == ["ann", "bob"]  # neither repeated
    assert "ann" in run.output_data["content"] and "bob" in run.output_data["content"]
    assert run.tokens_used == 30
    assert await _checkpoints(factory) == 0
    assert run_recovery._held == {}


async def test_a_tool_call_that_was_running_is_not_repeated(factory):
    world.hang_on = ("tool", "bob")
    run_id = await _start_agent(factory)
    await _crash(factory)
    await _recover(factory)

    run = await _get(factory, AgentExecution, run_id)
    assert run.status == "completed"
    assert world.sent == ["ann", "bob"]
    assert "its result was lost" in run.output_data["content"]


async def test_agent_run_without_tools_starts_again(factory):
    world.hang_on = ("model", "go")
    run_id = await _start_agent(factory, tools=())
    await _crash(factory)
    await _recover(factory)

    run = await _get(factory, AgentExecution, run_id)
    assert (run.status, run.output_data["content"]) == ("completed", "echo(go)")


async def test_a_run_in_progress_is_left_alone(factory):
    world.hang_on = ("model", "go")
    run_id = await _start_agent(factory, tools=())
    await asyncio.wait_for(world.reached.wait(), 5)

    assert await _recover(factory) == 0
    async with factory() as session:
        # Old but alive: the stale cleanup leaves it alone too.
        await session.execute(update(AgentExecution).values(started_at=datetime.utcnow() - timedelta(hours=9)))
        await session.commit()
        assert await AgentExecutorService(session).cleanup_stale_executions(max_age_hours=1) == 0
        await session.execute(update(RunCheckpoint).values(heartbeat_at=datetime(2026, 1, 1, tzinfo=timezone.utc)))
        await session.commit()
    await run_recovery.heartbeat(factory)
    assert await _recover(factory) == 0

    async with factory() as session:
        assert await AgentExecutorService(session).stop_agent_execution(run_id)
    assert (await _get(factory, AgentExecution, run_id)).status == "cancelled"
    assert await _checkpoints(factory) == 0


async def test_clean_shutdown_hands_the_run_over_at_once(factory):
    world.hang_on = ("tool", "ann")
    run_id = await _start_agent(factory)
    await asyncio.wait_for(world.reached.wait(), 5)

    await run_recovery.release_all(factory)
    assert run_recovery._held == {}
    assert (await _get(factory, AgentExecution, run_id)).status == "running"

    world.hang_on = None
    assert await _recover(factory) == 1
    assert (await _get(factory, AgentExecution, run_id)).status == "completed"


async def test_a_process_that_lost_its_lease_stops(factory):
    """It hung long enough for another process to take over, then woke up."""
    run_id = uuid.uuid4()
    async with factory() as session:
        old = await run_recovery.begin(session, run_id, run_recovery.KIND_AGENT)
        await session.commit()
        await run_recovery.fence(session, old)
        await session.execute(update(RunCheckpoint).values(lease_token="someone else"))
        await session.commit()
        with pytest.raises(run_recovery.RunLeaseLost):
            await run_recovery.fence(session, old)
        with pytest.raises(run_recovery.RunLeaseLost):
            await run_recovery.finish(session, old)
    assert await _checkpoints(factory) == 1


@pytest.mark.parametrize("setting, value, attempts, message", [
    ("max_attempts", 0, 0, "turned off"),
    ("max_attempts", 2, 2, "stopped during this run 3 times"),
    ("max_age_hours", 1, 0, "more than 1 hours"),
])
async def test_runs_that_should_not_resume_fail(factory, monkeypatch, setting, value, attempts, message):
    monkeypatch.setattr(get_settings().run_recovery, setting, value)
    world.hang_on = ("model", "go")
    run_id = await _start_agent(factory, tools=())
    await _crash(factory)
    async with factory() as session:
        await session.execute(update(RunCheckpoint).values(
            attempts=attempts, created_at=datetime.now(timezone.utc) - timedelta(hours=2)))
        await session.commit()
    await _recover(factory)

    run = await _get(factory, AgentExecution, run_id)
    assert run.status == "failed" and message in run.error_message
    assert len(world.model_calls) == 1
    assert await _checkpoints(factory) == 0


# ------------------------------------------------------------------ workflow runs


async def test_workflow_carries_on_at_the_interrupted_step_and_answers_the_chat(factory):
    async with factory() as session:
        first, second = await _agent(session, name="First"), await _agent(session, ["send"], name="Second")
        chain = await _chain(
            session, {"start": ChainNodeType.START, "a": first, "b": second, "end": ChainNodeType.END},
            [("start", "a"), ("a", "b"), ("b", "end")],
        )
        chat = ChatSession(user_id=uuid.uuid4(), chain_id=chain.id)
        session.add(chat)
        await session.commit()
        chat_id = chat.id
    world.hang_on = ("tool", "bob")
    await _start_chain(factory, chain.id, chat_session_id=chat_id)
    await _crash(factory)
    run = await _only(factory, ChainExecution)
    assert run.status == "running" and run.completed_nodes == ["start", "a"]

    assert await _recover(factory) == 1

    run = await _get(factory, ChainExecution, run.id)
    assert run.status == "completed"
    assert run.completed_nodes == ["start", "a", "b", "end"]
    assert sum(1 for c in world.model_calls if "go" in c and "echo" not in c) == 1  # step a ran once
    assert world.sent == ["ann", "bob"]
    assert await _checkpoints(factory) == 0
    message = await _only(factory, ChatMessage)
    assert message.session_id == chat_id and "ann" in message.content


async def test_a_step_that_had_ended_is_not_run_again(factory):
    """The agent finished, but the restart came before the workflow stored its result."""
    async with factory() as session:
        agent = await _agent(session, ["send"])
        chain = await _chain(session, {"start": ChainNodeType.START, "a": agent}, [("start", "a")])

    async def hang(*args):
        world.reached.set()
        await asyncio.Event().wait()

    with patch.object(ChainOrchestratorService, "_record_node_usage", side_effect=None) as record:
        # _record_node_usage runs right after the agent returns; hang in the step's next await instead.
        record.return_value = None
        original = ChainOrchestratorService._log_execution_event

        async def log(self, session, execution_id, node_id, event_type, *args, **kwargs):
            if event_type == "node_completed" and node_id == "a":
                await hang()
            return await original(self, session, execution_id, node_id, event_type, *args, **kwargs)

        with patch.object(ChainOrchestratorService, "_log_execution_event", log):
            await _start_chain(factory, chain.id)
            await _crash(factory)
    calls = len(world.model_calls)
    await _recover(factory)

    run = await _only(factory, ChainExecution)
    assert run.status == "completed" and run.completed_nodes == ["start", "a"]
    assert world.sent == ["ann", "bob"] and len(world.model_calls) == calls


async def test_routing_is_restored(factory):
    """A branch not taken stays skipped, and a finished parallel branch isn't run again."""
    never = {"rules": [{"field": "message", "operator": "eq", "value": "something else"}]}
    async with factory() as session:
        quick, slow, skipped = [await _agent(session, name=n) for n in ("Quick", "Slow", "Skipped")]
        chain = await _chain(
            session,
            {"start": ChainNodeType.START, "quick": quick, "mid": ChainNodeType.PARALLEL_SPLIT, "slow": slow,
             "skipped": skipped, "join": ChainNodeType.PARALLEL_JOIN, "end": ChainNodeType.END},
            [("start", "quick"), ("start", "mid"), ("mid", "slow"), ("start", "skipped", never),
             ("quick", "join"), ("slow", "join"), ("skipped", "join"), ("join", "end")],
        )
    real = FakeLLM.generate_response

    async def generate_response(self, messages, agent_config, **kwargs):
        if agent_config.name == "Slow" and not world.reached.is_set():
            await asyncio.sleep(0.1)  # let the other branch finish
            world.reached.set()
            await asyncio.Event().wait()
        world.sent.append(agent_config.name)
        return await real(self, messages)

    with patch.object(FakeLLM, "generate_response", generate_response):
        await _start_chain(factory, chain.id)
        await _crash(factory)
        assert "quick" in (await _only(factory, ChainExecution)).completed_nodes
        await _recover(factory)

    run = await _only(factory, ChainExecution)
    assert run.status == "completed"
    assert world.sent == ["Quick", "Slow"]
    assert run.node_results["__states__"]["skipped"] == "SKIPPED"
    assert run.node_results["__states__"]["end"] == "COMPLETED"


async def test_a_join_runs_when_its_last_open_branch_is_skipped(factory):
    never = {"rules": [{"field": "message", "operator": "eq", "value": "something else"}]}
    async with factory() as session:
        slow, other = await _agent(session, name="Slow"), await _agent(session, name="Other")
        chain = await _chain(
            session,
            {"start": ChainNodeType.START, "slow": slow, "skipped": other,
             "join": ChainNodeType.PARALLEL_JOIN, "end": ChainNodeType.END},
            [("start", "join"), ("start", "slow"), ("slow", "skipped", never), ("skipped", "join"), ("join", "end")],
        )
    await asyncio.wait_for(await _start_chain(factory, chain.id), 5)
    run = await _only(factory, ChainExecution)
    assert run.completed_nodes == ["start", "slow", "join", "end"]


async def test_a_cancelled_workflow_stops_and_is_not_resumed(factory):
    async with factory() as session:
        first, second = await _agent(session, name="First"), await _agent(session, name="Second")
        chain = await _chain(session, {"a": first, "b": second}, [("a", "b")])
    release = asyncio.Event()

    async def generate_response(self, messages, *args, **kwargs):
        world.model_calls.append("call")
        world.reached.set()
        await release.wait()
        return _response("done")

    with patch.object(FakeLLM, "generate_response", generate_response):
        running = await _start_chain(factory, chain.id)
        await asyncio.wait_for(world.reached.wait(), 5)
        run = await _only(factory, ChainExecution)
        async with factory() as session:
            await ChainOrchestratorService(session_maker=factory).cancel_execution(session, run.id)
        release.set()
        with pytest.raises((run_recovery.RunLeaseLost, ChainExecutionError)):
            await asyncio.wait_for(running, 5)

    assert len(world.model_calls) == 1  # the second step never started
    assert (await _get(factory, ChainExecution, run.id)).status == "cancelled"
    assert await _recover(factory) == 0


async def test_workflow_runs_from_before_checkpoints_are_failed(factory):
    async with factory() as session:
        chain = await _chain(session, {"start": ChainNodeType.START}, [])
        old = ChainExecution(chain_id=chain.id, status="running",
                             started_at=datetime.now(timezone.utc) - timedelta(hours=3))
        session.add(old)
        await session.commit()
        assert await run_recovery.fail_orphaned_chains(session) == 1
    assert (await _get(factory, ChainExecution, old.id)).status == "failed"
