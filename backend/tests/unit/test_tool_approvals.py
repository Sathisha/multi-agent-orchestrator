"""Human approval for side-effecting tools: pause, decide, resume."""

import json
import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from shared.config.settings import get_settings
from shared.models.agent import Agent, AgentExecution, AgentStatus, AgentType
from shared.models.audit import AuditLog
from shared.models.chain import Chain, ChainEdge, ChainExecution, ChainExecutionLog, ChainNode, ChainNodeType, ChainStatus
from shared.models.chat import ChatMessage, ChatSession
from shared.models.tool_approval import ToolApproval, arguments_hash
from shared.schemas.step_input import StepInputError, check_answers, parse_fields, prefill
from shared.services.agent_runtime import AgentRuntime, ToolApprovalRequired
from shared.services.llm_providers.base import LLMMessage, LLMResponse, LLMUsage
from shared.services.llm_providers.tools import ToolCall, ToolDefinition
from shared.services.tool_approval import (
    ApprovalConflict,
    ApprovalForbidden,
    ToolApprovalService,
    ToolGate,
    resume_decided_runs,
    resume_run,
)

DELETE = ToolDefinition(
    name="delete_file",
    description="Delete a file",
    input_schema={"type": "object", "properties": {"path": {"type": "string"}}},
)


def _response(content="", calls=None, tokens=10):
    return LLMResponse(
        content=content,
        model="test-model",
        usage=LLMUsage(prompt_tokens=tokens - 2, completion_tokens=2, total_tokens=tokens),
        finish_reason="tool_calls" if calls else "stop",
        response_time_ms=1,
        provider="openai",
        tool_calls=calls or [],
    )


def _delete_call(call_id="c1", path="/tmp/x"):
    return ToolCall(id=call_id, name="delete_file", arguments={"path": path})


class ScriptedModel:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests = []

    async def __call__(self, messages, tools, tool_choice):
        self.requests.append(list(messages))
        return self.responses.pop(0)


async def _allow(text, call):
    return text


# ------------------------------------------------------------------ runtime


async def test_loop_pauses_and_resumes_from_checkpoint():
    model = ScriptedModel(_response(calls=[_delete_call()], tokens=10))
    gated = AsyncMock(side_effect=ToolApprovalRequired("delete_file", {"path": "/tmp/x"}))
    messages = [LLMMessage(role="system", content="sys"), LLMMessage(role="user", content="delete it")]

    paused = await AgentRuntime().run_tool_loop(messages, [DELETE], model, gated, _allow)

    assert paused.response is None and paused.paused is not None
    assert paused.paused.request.tool_name == "delete_file"
    checkpoint = json.loads(json.dumps(paused.paused.checkpoint))  # stored as JSON
    assert checkpoint["pending_calls"][0]["id"] == "c1"

    model2 = ScriptedModel(_response("Deleted.", tokens=15))
    run_tool = AsyncMock(return_value={"status": "success", "output": "ok"})
    done = await AgentRuntime().run_tool_loop(None, [DELETE], model2, run_tool, _allow, resume=checkpoint)

    run_tool.assert_awaited_once_with("delete_file", {"path": "/tmp/x"})
    assert done.response.content == "Deleted."
    assert done.usage.total_tokens == 25  # usage carried across the pause
    sent = model2.requests[0]
    assert [m.role for m in sent] == ["system", "user", "assistant", "tool"]
    assert sent[-1].tool_call_id == "c1"
    assert done.tool_executions[0]["tool"] == "delete_file"


async def test_later_calls_in_the_same_turn_wait_for_the_first():
    model = ScriptedModel(_response(calls=[_delete_call("c1", "/a"), _delete_call("c2", "/b")]))
    gated = AsyncMock(side_effect=ToolApprovalRequired("delete_file", {"path": "/a"}))

    paused = await AgentRuntime().run_tool_loop([], [DELETE], model, gated, _allow)

    assert [c["id"] for c in paused.paused.checkpoint["pending_calls"]] == ["c1", "c2"]


# ------------------------------------------------------------------ gate


def _approval(status, **kw):
    return SimpleNamespace(
        id=uuid.uuid4(), status=status, decided_by=uuid.uuid4(), decision_reason=kw.get("reason"),
        executed_at=None, result=None,
    )


async def test_gate_without_decision_asks_for_approval():
    gate = ToolGate(MagicMock(), {})
    tool = SimpleNamespace(id=uuid.uuid4(), name="delete_file")
    with pytest.raises(ToolApprovalRequired) as exc:
        await gate.run(tool, {"path": "/a"}, AsyncMock())
    assert exc.value.tool_id == str(tool.id)


async def test_gate_runs_an_approved_call_once():
    session = MagicMock(commit=AsyncMock())
    approval = _approval("approved")
    gate = ToolGate(session, {("delete_file", arguments_hash({"path": "/a"})): approval})
    execute = AsyncMock(return_value={"status": "success", "output": "gone"})
    tool = SimpleNamespace(id=uuid.uuid4(), name="delete_file")

    first = await gate.run(tool, {"path": "/a"}, execute)
    second = await gate.run(tool, {"path": "/a"}, execute)  # a replayed run

    assert first == second == {"status": "success", "output": "gone"}
    execute.assert_awaited_once()
    assert execute.call_args.args[0]["approval_id"] == str(approval.id)
    assert approval.executed_at is not None


async def test_gate_answers_a_rejected_call_without_running_it():
    approval = _approval("rejected", reason="wrong file")
    gate = ToolGate(MagicMock(), {("delete_file", arguments_hash({"path": "/a"})): approval})
    execute = AsyncMock()

    result = await gate.run(SimpleNamespace(id=None, name="delete_file"), {"path": "/a"}, execute)

    execute.assert_not_called()
    assert result["status"] == "error" and "wrong file" in result["error"]


async def test_tool_needing_approval_never_runs_without_a_gate():
    from shared.services.tool_executor import ToolExecutorService

    service = ToolExecutorService(MagicMock())
    tool = SimpleNamespace(id=uuid.uuid4(), name="delete_file", requires_approval=True)
    service.tool_registry = MagicMock(list_tools=AsyncMock(return_value=[tool]), execute_tool=AsyncMock())

    result = await service.execute_tool_by_name("delete_file", {"path": "/a"}, "u1")

    assert result["status"] == "error" and "approval" in result["error"]
    service.tool_registry.execute_tool.assert_not_called()


def test_mcp_tools_need_approval_unless_read_only():
    from shared.services.mcp_gateway import mcp_tool_is_read_only

    assert mcp_tool_is_read_only({"readOnlyHint": True})
    assert not mcp_tool_is_read_only({"destructiveHint": False})
    assert not mcp_tool_is_read_only(None)


def test_tool_flag_round_trips_through_metadata():
    from shared.models.tool import Tool, ToolRequest, ToolResponse

    tool = Tool(**ToolRequest(name="t", requires_approval=True).model_dump(exclude={"secrets"}))
    assert tool.requires_approval is True
    assert tool.tool_config_metadata["requires_approval"] is True


# ------------------------------------------------------------------ end to end (SQLite)


class FakeRegistry:
    """Stands in for ToolRegistryService: one tool that needs approval."""

    calls = []

    def __init__(self, *args, **kwargs):
        self.tool = SimpleNamespace(
            id=TOOL_ID, name="delete_file", description="Delete a file", requires_approval=True,
            input_schema=DELETE.input_schema, tool_type="custom",
        )

    async def list_tools(self, **kwargs):
        return [self.tool]

    async def get_tool(self, tool_id):
        return self.tool

    async def execute_tool(self, user_id, tool_id, inputs, context=None, timeout_override=None):
        FakeRegistry.calls.append({"inputs": inputs, "context": context})
        return {"status": "success", "outputs": {"deleted": inputs["path"]}}


TOOL_ID = uuid.uuid4()


class FakeLLM:
    """Model that deletes a file, then answers with what the tool said."""

    def __init__(self, *args, **kwargs):
        pass

    async def generate(self, messages, agent_config, tools=None, tool_choice=None, credentials=None):
        tool_messages = [m for m in messages if m.role == "tool"]
        if not tool_messages:
            return _response(calls=[_delete_call()])
        return _response(f"Result: {tool_messages[-1].content}")

    async def generate_response(self, *args, **kwargs):
        return _response("plain")


@pytest.fixture
def async_engine(isolated_engine):
    return isolated_engine


@pytest.fixture
def factory(async_engine):
    def make():
        return AsyncSession(async_engine, expire_on_commit=False)
    return make


@pytest.fixture
def approval_env(monkeypatch, factory):
    settings = get_settings()
    monkeypatch.setattr(settings.tool_approval, "allow_self_approval", True)
    FakeRegistry.calls = []
    with patch("shared.services.tool_executor.ToolRegistryService", FakeRegistry), \
         patch("shared.services.agent_executor.LLMService", FakeLLM), \
         patch("shared.services.agent_executor.AgentExecutorService._create_memory_service",
               AsyncMock(return_value=None)), \
         patch("shared.services.tool_approval._session_factory", return_value=factory):
        yield settings


async def _agent(session):
    from shared.models.tool import Tool

    if await session.get(Tool, TOOL_ID) is None:
        session.add(Tool(id=TOOL_ID, name=f"delete_file_{TOOL_ID.hex[:6]}", requires_approval=True))
    agent = Agent(
        name="Janitor", type=AgentType.CONVERSATIONAL, status=AgentStatus.ACTIVE,
        config={"llm_provider": "openai", "model_name": "gpt-4o", "memory_enabled": False},
        system_prompt="You tidy up.", available_tools=["delete_file"],
    )
    session.add(agent)
    await session.commit()
    return agent


async def test_agent_run_pauses_then_continues_after_approval(approval_env, factory):
    from shared.services.agent_executor import AgentExecutorService, ExecutionStatus

    async with factory() as session:
        agent = await _agent(session)
        user = SimpleNamespace(id=uuid.uuid4())
        result = await AgentExecutorService(session).execute_agent(
            str(agent.id), {"message": "delete /tmp/x"}, user_id=str(user.id)
        )

    assert result.status == ExecutionStatus.AWAITING_APPROVAL
    assert result.output_data["approval"]["tool_name"] == "delete_file"
    assert FakeRegistry.calls == []  # nothing ran yet

    approval_id = uuid.UUID(result.output_data["approval"]["id"])
    async with factory() as session:
        row = await session.get(AgentExecution, uuid.UUID(result.execution_id))
        assert row.status == "awaiting_approval"
        await ToolApprovalService(session).decide(approval_id, user, approve=True, reason="ok")
    await resume_run(approval_id)
    await resume_run(approval_id)  # a second resume is a no-op

    assert len(FakeRegistry.calls) == 1
    assert FakeRegistry.calls[0]["context"]["approval_id"] == str(approval_id)
    async with factory() as session:
        row = await session.get(AgentExecution, uuid.UUID(result.execution_id))
        assert row.status == "completed"
        assert "deleted" in row.output_data["content"]
        approval = await session.get(ToolApproval, approval_id)
        assert approval.resumed_at is not None and approval.executed_at is not None
        events = (await session.execute(
            select(AuditLog.event_type).where(AuditLog.source_service == "tool_approval")
        )).scalars().all()
        assert sorted(events) == ["tool_approval_decided", "tool_approval_requested"]


async def test_nul_characters_do_not_reach_the_database(approval_env, factory, monkeypatch):
    """PostgreSQL's JSONB rejects them. The approved call must still be recognised."""
    from shared.services.agent_executor import AgentExecutorService

    async def execute_tool(self, user_id, tool_id, inputs, context=None, timeout_override=None):
        FakeRegistry.calls.append(inputs)
        return {"status": "success", "outputs": {"raw": "a\x00b", "list": ["\x00c"]}}

    monkeypatch.setattr(FakeRegistry, "execute_tool", execute_tool)
    monkeypatch.setitem(globals(), "_delete_call", lambda original=_delete_call: original(path="/tmp/\x00x"))
    async with factory() as session:
        agent = await _agent(session)
        result = await AgentExecutorService(session).execute_agent(str(agent.id), {"message": "go"})
        approval_id = uuid.UUID(result.output_data["approval"]["id"])
        await ToolApprovalService(session).decide(approval_id, SimpleNamespace(id=uuid.uuid4()), approve=True)
    await resume_run(approval_id)

    assert FakeRegistry.calls == [{"path": "/tmp/x"}]  # what the reviewer saw
    async with factory() as session:
        approval = await session.get(ToolApproval, approval_id)
        assert approval.arguments == {"path": "/tmp/x"}
        assert "\\u0000" not in json.dumps(approval.resume_state)
        assert '"raw": "ab"' in json.dumps(approval.result) and "u0000" not in json.dumps(approval.result)
        assert (await session.get(AgentExecution, uuid.UUID(result.execution_id))).status == "completed"


async def test_rejected_call_does_not_run(approval_env, factory):
    from shared.services.agent_executor import AgentExecutorService

    async with factory() as session:
        agent = await _agent(session)
        result = await AgentExecutorService(session).execute_agent(str(agent.id), {"message": "delete"})
    approval_id = uuid.UUID(result.output_data["approval"]["id"])
    async with factory() as session:
        await ToolApprovalService(session).decide(
            approval_id, SimpleNamespace(id=uuid.uuid4()), approve=False, reason="keep it"
        )
    await resume_run(approval_id)

    assert FakeRegistry.calls == []
    async with factory() as session:
        row = await session.get(AgentExecution, uuid.UUID(result.execution_id))
        assert row.status == "completed"
        assert "keep it" in row.output_data["content"]


async def test_decisions_are_final_and_self_approval_can_be_off(approval_env, factory, monkeypatch):
    from shared.services.agent_executor import AgentExecutorService

    requester = SimpleNamespace(id=uuid.uuid4())
    async with factory() as session:
        agent = await _agent(session)
        result = await AgentExecutorService(session).execute_agent(
            str(agent.id), {"message": "delete"}, user_id=str(requester.id)
        )
    approval_id = uuid.UUID(result.output_data["approval"]["id"])

    monkeypatch.setattr(approval_env.tool_approval, "allow_self_approval", False)
    async with factory() as session:
        with pytest.raises(ApprovalForbidden):
            await ToolApprovalService(session).decide(approval_id, requester, approve=True)
        await ToolApprovalService(session).decide(approval_id, SimpleNamespace(id=uuid.uuid4()), approve=True)
        with pytest.raises(ApprovalConflict):
            await ToolApprovalService(session).decide(approval_id, SimpleNamespace(id=uuid.uuid4()), approve=False)


async def test_a_restarted_run_belongs_to_whoever_restarted_it(approval_env, factory, monkeypatch):
    """Otherwise its starter could approve their own calls with self-approval off."""
    from fastapi import HTTPException

    from shared.api.agent_executor import restart_execution
    from shared.services.agent_executor import AgentExecutorService, lifecycle_manager

    monkeypatch.setattr("shared.services.agent_executor.AsyncSessionLocal", factory)
    monkeypatch.setattr(approval_env.tool_approval, "allow_self_approval", False)
    starter, restarter = SimpleNamespace(id=uuid.uuid4()), SimpleNamespace(id=uuid.uuid4())
    async with factory() as session:
        agent = await _agent(session)
        first = await AgentExecutorService(session).execute_agent(
            str(agent.id), {"message": "delete"}, user_id=str(starter.id)
        )
        response = await restart_execution(uuid.UUID(first.execution_id), session, restarter)
        await lifecycle_manager.execution_tasks[response.execution_id]

    async with factory() as session:
        run = await session.get(AgentExecution, uuid.UUID(response.execution_id))
        assert (run.status, run.created_by) == ("awaiting_approval", restarter.id)
        approval_id = uuid.UUID(run.output_data["approval"]["id"])
        with pytest.raises(ApprovalForbidden):
            await ToolApprovalService(session).decide(approval_id, restarter, approve=True)

        (await session.get(Agent, agent.id)).is_deleted = True
        await session.commit()
        with pytest.raises(HTTPException) as refused:
            await restart_execution(uuid.UUID(first.execution_id), session, restarter)
        assert refused.value.status_code == 400


async def test_overdue_calls_expire(approval_env, factory):
    from shared.services.agent_executor import AgentExecutorService

    async with factory() as session:
        agent = await _agent(session)
        result = await AgentExecutorService(session).execute_agent(str(agent.id), {"message": "delete"})
    approval_id = uuid.UUID(result.output_data["approval"]["id"])
    async with factory() as session:
        approval = await session.get(ToolApproval, approval_id)
        approval.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        await session.commit()
        assert await ToolApprovalService(session).expire_overdue() == [approval_id]
    await resume_run(approval_id)

    assert FakeRegistry.calls == []
    async with factory() as session:
        row = await session.get(AgentExecution, uuid.UUID(result.execution_id))
        assert row.status == "completed" and "in time" in row.output_data["content"]


async def test_chain_pauses_and_posts_the_answer_to_chat(approval_env, factory):
    from shared.services.chain_orchestrator import ChainOrchestratorService
    from shared.services.chat_response import awaiting_approval_message

    async with factory() as session:
        agent = await _agent(session)
        chain = Chain(name="Tidy", status=ChainStatus.ACTIVE)
        session.add(chain)
        await session.flush()
        for node_id, node_type, agent_id in (
            ("start", ChainNodeType.START, None), ("tidy", ChainNodeType.AGENT, agent.id), ("end", ChainNodeType.END, None)
        ):
            session.add(ChainNode(chain_id=chain.id, node_id=node_id, node_type=node_type, label=node_id, agent_id=agent_id))
        session.add(ChainEdge(chain_id=chain.id, edge_id="e1", source_node_id="start", target_node_id="tidy"))
        session.add(ChainEdge(chain_id=chain.id, edge_id="e2", source_node_id="tidy", target_node_id="end"))
        await session.commit()

        orchestrator = ChainOrchestratorService(session_maker=factory)
        execution = await orchestrator.execute_chain(session, chain.id, {"message": "delete /tmp/x"})
        assert execution.status == "awaiting_approval"
        assert execution.node_results["tidy"]["awaiting_approval"] is True

        chat = ChatSession(user_id=uuid.uuid4(), chain_id=chain.id)
        session.add(chat)
        await session.flush()
        waiting = awaiting_approval_message(execution)
        assert "delete_file" in waiting["content"]
        session.add(ChatMessage(session_id=chat.id, role="assistant", execution_id=execution.id, **waiting))
        await session.commit()
        approval_id = uuid.UUID(execution.node_results["tidy"]["approval"]["id"])
        chain_execution_id, chat_id = execution.id, chat.id

    async with factory() as session:
        approval = await session.get(ToolApproval, approval_id)
        assert approval.chain_execution_id == chain_execution_id and approval.chain_node_id == "tidy"
        await ToolApprovalService(session).decide(approval_id, SimpleNamespace(id=uuid.uuid4()), approve=True)
    await resume_run(approval_id)

    assert len(FakeRegistry.calls) == 1
    async with factory() as session:
        execution = await session.get(ChainExecution, chain_execution_id)
        assert execution.status == "completed"
        assert "deleted" in json.dumps(execution.output_data)
        messages = (await session.execute(
            select(ChatMessage).where(ChatMessage.session_id == chat_id).order_by(ChatMessage.created_at)
        )).scalars().all()
        assert len(messages) == 2
        assert "deleted" in messages[-1].content


# ------------------------------------------------------------------ workflow approval steps


async def _step_chain(session, config=None, extra_nodes=(), extra_edges=(), step=ChainNodeType.APPROVAL):
    """start -> check (approval or input) -> end, plus whatever a test adds."""
    chain = Chain(name="Newsletter", status=ChainStatus.ACTIVE)
    session.add(chain)
    await session.flush()
    nodes = [("start", ChainNodeType.START, None), ("check", step, config or {}),
             ("end", ChainNodeType.END, None), *extra_nodes]
    edges = [("e1", "start", "check", None), ("e2", "check", "end", None), *extra_edges]
    for node_id, node_type, node_config in nodes:
        session.add(ChainNode(chain_id=chain.id, node_id=node_id, node_type=node_type, label=node_id,
                              config=node_config or {}))
    for edge_id, source, target, condition in edges:
        session.add(ChainEdge(chain_id=chain.id, edge_id=edge_id, source_node_id=source, target_node_id=target,
                              condition=condition))
    await session.commit()
    return chain


async def _run_to_step(factory, **kwargs):
    from shared.services.chain_orchestrator import ChainOrchestratorService

    async with factory() as session:
        chain = await _step_chain(session, **kwargs)
        execution = await ChainOrchestratorService(session_maker=factory).execute_chain(
            session, chain.id, {"message": "Draft"}, user_id=uuid.uuid4()
        )
        assert execution.status == "awaiting_approval"
        return execution.id, uuid.UUID(execution.node_results["check"]["approval"]["id"])


async def _decide_and_resume(factory, approval_id, approve, reason=None, values=None):
    async with factory() as session:
        await ToolApprovalService(session).decide(
            approval_id, SimpleNamespace(id=uuid.uuid4()), approve=approve, reason=reason, values=values
        )
    await resume_run(approval_id)


async def _sweep(factory, **kwargs):
    tasks = await resume_decided_runs(factory, **kwargs)
    await asyncio.gather(*tasks)
    return len(tasks)


async def test_workflow_step_waits_then_passes_its_input_on(approval_env, factory):
    execution_id, approval_id = await _run_to_step(factory, config={"instructions": "Check the tone", "timeout_hours": 2})
    async with factory() as session:
        approval = await session.get(ToolApproval, approval_id)
        assert (approval.kind, approval.tool_name, approval.instructions) == ("workflow_step", "check", "Check the tone")
        assert approval.arguments == {"message": "Draft"}
        assert approval.agent_execution_id is None and approval.chain_execution_id == execution_id
        expires = approval.expires_at.replace(tzinfo=approval.expires_at.tzinfo or timezone.utc)
        assert timedelta(hours=1) < expires - datetime.now(timezone.utc) <= timedelta(hours=2)

    await _decide_and_resume(factory, approval_id, True, "ship it")
    await resume_run(approval_id)  # a second resume is a no-op

    async with factory() as session:
        execution = await session.get(ChainExecution, execution_id)
        assert execution.status == "completed"
        assert execution.output_data["message"] == "Draft"
        assert execution.output_data["approval"]["decision"] == "approved"
        assert execution.output_data["approval"]["reason"] == "ship it"
        assert execution.completed_nodes == ["start", "check", "end"]
        events = (await session.execute(
            select(AuditLog.resource_type).where(AuditLog.source_service == "tool_approval")
        )).scalars().all()
        assert events == ["workflow", "workflow"]


async def test_rejected_step_stops_the_workflow(approval_env, factory):
    from shared.services.chat_response import chat_reply

    execution_id, approval_id = await _run_to_step(factory)
    await _decide_and_resume(factory, approval_id, False, "wrong list")

    async with factory() as session:
        execution = await session.get(ChainExecution, execution_id)
        assert execution.status == "cancelled"
        assert "wrong list" in execution.error_message
        assert execution.node_results["__states__"]["check"] == "REJECTED"
        assert "end" not in execution.completed_nodes
        assert chat_reply(execution)[0] == execution.error_message


async def test_expired_step_stops_the_workflow(approval_env, factory):
    execution_id, approval_id = await _run_to_step(factory)
    async with factory() as session:
        (await session.get(ToolApproval, approval_id)).expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        await session.commit()
        await ToolApprovalService(session).expire_overdue()
    await resume_run(approval_id)

    async with factory() as session:
        execution = await session.get(ChainExecution, execution_id)
        assert execution.status == "cancelled" and "in time" in execution.error_message


def _decision_is(value):
    return {"rules": [{"field": "approval.decision", "operator": "eq", "value": value}]}


async def test_rejection_can_route_to_another_branch(approval_env, factory):
    async with factory() as session:
        from shared.services.chain_orchestrator import ChainOrchestratorService

        chain = Chain(name="Routes", status=ChainStatus.ACTIVE)
        session.add(chain)
        await session.flush()
        for node_id, node_type, config in (
            ("check", ChainNodeType.APPROVAL, {"on_reject": "continue"}),
            ("send", ChainNodeType.PARALLEL_SPLIT, {}), ("rework", ChainNodeType.PARALLEL_SPLIT, {}),
        ):
            session.add(ChainNode(chain_id=chain.id, node_id=node_id, node_type=node_type, label=node_id, config=config))
        for target, decision in (("send", "approved"), ("rework", "rejected")):
            session.add(ChainEdge(chain_id=chain.id, edge_id=f"to-{target}", source_node_id="check",
                                  target_node_id=target, condition=_decision_is(decision)))
        await session.commit()
        execution = await ChainOrchestratorService(session_maker=factory).execute_chain(
            session, chain.id, {"message": "Draft"}
        )
        execution_id = execution.id
        approval_id = uuid.UUID(execution.node_results["check"]["approval"]["id"])

    await _decide_and_resume(factory, approval_id, False)

    async with factory() as session:
        execution = await session.get(ChainExecution, execution_id)
        assert execution.status == "completed"
        assert execution.completed_nodes == ["check", "rework"]
        assert execution.node_results["__states__"]["send"] == "SKIPPED"


async def test_decision_made_while_another_branch_runs_is_not_lost(approval_env, factory, monkeypatch):
    """The resume such a decision starts finds the chain still running and does nothing."""
    from shared.services.chain_orchestrator import ChainOrchestratorService

    original = ChainOrchestratorService._run_execution_logic
    decided = []

    async def decide_before_the_chain_pauses(self, session, execution, *args, **kwargs):
        if not decided:
            pause = self._execute_chain_internal

            async def internal(*a, **k):
                try:
                    return await pause(*a, **k)
                finally:
                    decided.append(uuid.UUID(execution.node_results["check"]["approval"]["id"]))
                    await _decide_and_resume(factory, decided[0], True)

            with patch.object(self, "_execute_chain_internal", internal):
                return await original(self, session, execution, *args, **kwargs)
        return await original(self, session, execution, *args, **kwargs)

    monkeypatch.setattr(ChainOrchestratorService, "_run_execution_logic", decide_before_the_chain_pauses)
    async with factory() as session:
        chain = await _step_chain(session)
        execution = await ChainOrchestratorService(session_maker=factory).execute_chain(
            session, chain.id, {"message": "Draft"}
        )
        assert decided and execution.status == "completed"


@pytest.mark.parametrize("config, ok", [
    ({}, True), ({"timeout_hours": 0, "on_reject": "continue", "instructions": "x"}, True),
    ({"timeout_hours": None}, True), ({"timeout_hours": -1}, False), ({"timeout_hours": "4"}, False),
    ({"timeout_hours": True}, False), ({"on_reject": "maybe"}, False), ({"instructions": 3}, False),
])
async def test_step_config_is_validated(factory, config, ok):
    from shared.services.chain_orchestrator import ChainOrchestratorService

    async with factory() as session:
        chain = await _step_chain(session, config=config)
        result = await ChainOrchestratorService().validate_chain(session, chain.id)
    assert result.is_valid is ok, result.errors


# ------------------------------------------------------------------ workflow input steps

FIELDS = [
    {"name": "audience", "label": "Who is it for?", "type": "select", "options": ["team", "customers"], "required": True},
    {"name": "message", "type": "multiline"},
    {"name": "copies", "type": "number", "default": 1},
]


async def _run_to_input(factory, **config):
    return await _run_to_step(factory, config={"fields": FIELDS, **config}, step=ChainNodeType.INPUT)


async def test_input_step_passes_the_answers_on(approval_env, factory):
    execution_id, approval_id = await _run_to_input(factory, instructions="Polish it")
    async with factory() as session:
        approval = await session.get(ToolApproval, approval_id)
        assert (approval.kind, approval.instructions) == ("workflow_input", "Polish it")
        # A field named like incoming data starts with that data.
        assert [f.default for f in approval.input_fields] == [None, "Draft", 1]
        execution = await session.get(ChainExecution, execution_id)
        summary = execution.node_results["check"]["approval"]
        assert [f["name"] for f in summary["input_fields"]] == ["audience", "message", "copies"]

    await _decide_and_resume(factory, approval_id, True, values={"audience": "team", "message": "Final"})

    async with factory() as session:
        execution = await session.get(ChainExecution, execution_id)
        assert execution.status == "completed"
        output = execution.output_data
        assert (output["audience"], output["message"], output["copies"]) == ("team", "Final", 1)
        assert output["approval"]["decision"] == "approved"
        logs = (await session.execute(
            select(AuditLog).where(AuditLog.source_service == "tool_approval").order_by(AuditLog.created_at)
        )).scalars().all()
        assert "waits for input" in logs[0].message
        assert "answers_sha256" in logs[1].details and "Final" not in json.dumps(logs[1].details)


async def test_wrong_answers_leave_the_step_waiting(approval_env, factory):
    execution_id, approval_id = await _run_to_input(factory)
    async with factory() as session:
        service = ToolApprovalService(session)
        user = SimpleNamespace(id=uuid.uuid4())
        with pytest.raises(StepInputError, match=r"Unknown field 'x'. Who is it for\? is required. copies must be a number"):
            await service.decide(approval_id, user, approve=True, values={"x": 1, "copies": "two"})
        with pytest.raises(StepInputError, match="must be one of: team, customers"):
            await service.decide(approval_id, user, approve=True, values={"audience": "press"})
        assert (await service.get(approval_id)).status == "pending"
        assert (await session.get(ChainExecution, execution_id)).status == "awaiting_approval"


async def test_approval_step_takes_no_answers(approval_env, factory):
    _, approval_id = await _run_to_step(factory)
    async with factory() as session:
        with pytest.raises(StepInputError):
            await ToolApprovalService(session).decide(
                approval_id, SimpleNamespace(id=uuid.uuid4()), approve=True, values={"a": 1}
            )


async def test_declined_input_step(approval_env, factory):
    execution_id, approval_id = await _run_to_input(factory)
    await _decide_and_resume(factory, approval_id, False, "no idea")
    async with factory() as session:
        execution = await session.get(ChainExecution, execution_id)
        assert execution.status == "cancelled"
        assert "Someone declined the step check" in execution.error_message and "no idea" in execution.error_message

    execution_id, approval_id = await _run_to_input(factory, on_reject="continue")
    await _decide_and_resume(factory, approval_id, False)
    async with factory() as session:
        output = (await session.get(ChainExecution, execution_id)).output_data
        assert output["message"] == "Draft" and "audience" not in output
        assert output["approval"]["decision"] == "rejected" and "answers" not in output["approval"]


async def test_the_next_agent_reads_the_answers(approval_env, factory, monkeypatch):
    """Agents read only ``message``, so the other answers are added to it, also past an approval step."""
    from shared.services.agent_executor import AgentExecutionResult, AgentExecutorService, ExecutionStatus
    from shared.services.chain_orchestrator import ChainOrchestratorService

    seen = []

    async def execute_agent(self, agent_id, input_data, **kwargs):
        seen.append(input_data["message"])
        return AgentExecutionResult(execution_id="r", status=ExecutionStatus.COMPLETED, output_data={"content": "ok"})

    monkeypatch.setattr(AgentExecutorService, "execute_agent", execute_agent)
    async with factory() as session:
        agent = await _agent(session)
        chain = await _step_chain(
            session, config={"fields": FIELDS}, step=ChainNodeType.INPUT,
            extra_nodes=[("sign", ChainNodeType.APPROVAL, None), ("write", ChainNodeType.AGENT, None)],
            extra_edges=[("e3", "check", "sign", None), ("e4", "sign", "write", None)],
        )
        node = (await session.execute(select(ChainNode).where(
            ChainNode.chain_id == chain.id, ChainNode.node_id == "write"))).scalar_one()
        node.agent_id = agent.id
        await session.commit()
        execution = await ChainOrchestratorService(session_maker=factory).execute_chain(
            session, chain.id, {"message": "Draft"}
        )
        execution_id = execution.id
    for node_id, values in (("check", {"audience": "team", "message": "Final"}), ("sign", None)):
        async with factory() as session:
            waiting = (await session.get(ChainExecution, execution_id)).node_results[node_id]["approval"]["id"]
        await _decide_and_resume(factory, uuid.UUID(waiting), True, values=values)

    assert seen == ["Final\n\nWho is it for?: team\ncopies: 1"]
    async with factory() as session:
        assert (await session.get(ChainExecution, execution_id)).node_results["sign"]["output"]["message"] == "Final"


@pytest.mark.parametrize("fields, problem", [
    (None, "at least one field"), ([], "at least one field"), ("a", "at least one field"),
    ([{"name": "a b"}], "name"), ([{"name": "approval"}], "reserved"), ([{"name": "a"}, {"name": "a"}], "used twice"),
    ([{"name": "a", "type": "select"}], "needs options"), ([{"name": "a", "type": "date"}], "type"),
    ([{"name": "a", "type": "number", "default": "x"}], "must be a number"),
    ([{"name": "a", "colour": "red"}], "colour"), ([{"name": f"f{i}"} for i in range(21)], "at most 20"),
    (FIELDS, None),
])
async def test_input_fields_are_validated(factory, fields, problem):
    from shared.services.chain_orchestrator import ChainOrchestratorService

    async with factory() as session:
        chain = await _step_chain(session, config={"fields": fields}, step=ChainNodeType.INPUT)
        result = await ChainOrchestratorService().validate_chain(session, chain.id)
    assert result.is_valid is (problem is None)
    if problem:
        assert problem in result.errors[0]


def test_answers_keep_defaults_and_can_be_cleared():
    fields = parse_fields({"fields": [{"name": "a", "default": "x"}, {"name": "ok", "type": "boolean", "required": True}]})
    assert check_answers(fields, {"ok": False}) == {"a": "x", "ok": False}
    assert check_answers(fields, {"ok": True, "a": ""}) == {"a": "", "ok": True}
    with pytest.raises(StepInputError, match="ok is required"):
        check_answers(fields, {"a": "y"})


def test_prefill_ignores_values_that_do_not_fit():
    fields = prefill(parse_fields({"fields": FIELDS}), {"audience": "press", "message": {"a": 1}, "copies": 3})
    assert [f.default for f in fields] == [None, None, 3]


async def test_input_step_over_http(approval_env, factory, monkeypatch):
    """The API returns the fields and answers 422 to unusable values."""
    from fastapi import HTTPException

    from shared.api import tool_approvals as api
    from shared.models.tool_approval import ToolApprovalDecision

    resumed = AsyncMock()
    monkeypatch.setattr(api, "resume_run", resumed)
    _, approval_id = await _run_to_input(factory)
    user = SimpleNamespace(id=uuid.uuid4())
    async with factory() as session:
        shown = await api.get_tool_approval(approval_id, session)
        assert shown.kind == "workflow_input" and shown.input_fields[0].options == ["team", "customers"]
        with pytest.raises(HTTPException) as refused:
            await api.approve_tool_call(approval_id, ToolApprovalDecision(values={}), session, user)
        assert refused.value.status_code == 422 and "is required" in refused.value.detail
        resumed.assert_not_called()
        done = await api.approve_tool_call(approval_id, ToolApprovalDecision(values={"audience": "team"}), session, user)
        assert done.status == "approved" and done.input_values["audience"] == "team"


# ------------------------------------------------------------------ runs that end while they wait


async def test_waiting_workflow_run_can_be_cancelled(approval_env, factory):
    from shared.services.chain_orchestrator import ChainOrchestratorService

    execution_id, approval_id = await _run_to_step(factory)
    async with factory() as session:
        chain_id = (await session.get(ChainExecution, execution_id)).chain_id
        chat = ChatSession(user_id=uuid.uuid4(), chain_id=chain_id)
        session.add(chat)
        await session.flush()
        session.add(ChatMessage(session_id=chat.id, role="assistant", content="Waiting", execution_id=execution_id))
        await session.commit()
        await ChainOrchestratorService(session_maker=factory).cancel_execution(session, execution_id)

    async with factory() as session:
        execution = await session.get(ChainExecution, execution_id)
        assert execution.status == "cancelled" and execution.completed_at is not None
        approval = await session.get(ToolApproval, approval_id)
        assert (approval.status, approval.decision_reason) == ("cancelled", "The workflow run was cancelled")
        with pytest.raises(ApprovalConflict):
            await ToolApprovalService(session).decide(approval_id, SimpleNamespace(id=uuid.uuid4()), approve=True)
        events = (await session.execute(select(ChainExecutionLog.event_type))).scalars().all()
        assert "execution_cancelled" in events
        messages = (await session.execute(select(ChatMessage.content))).scalars().all()
        assert "This request was stopped." in messages
        with pytest.raises(ValueError):
            await ChainOrchestratorService(session_maker=factory).cancel_execution(session, execution_id)


async def _two_steps(factory):
    """A run that waits at two parallel approval steps."""
    from shared.services.chain_orchestrator import ChainOrchestratorService

    async with factory() as session:
        chain = await _step_chain(
            session, extra_nodes=[("other", ChainNodeType.APPROVAL, {})], extra_edges=[("e3", "start", "other", None)]
        )
        execution = await ChainOrchestratorService(session_maker=factory).execute_chain(session, chain.id, {"message": "x"})
        return execution.id, *(uuid.UUID(execution.node_results[n]["approval"]["id"]) for n in ("check", "other"))


async def test_a_rejection_closes_the_requests_of_other_branches(approval_env, factory):
    execution_id, rejected, other = await _two_steps(factory)
    await _decide_and_resume(factory, rejected, False)
    async with factory() as session:
        assert (await session.get(ChainExecution, execution_id)).status == "cancelled"
        assert (await session.get(ToolApproval, rejected)).status == "rejected"
        assert (await session.get(ToolApproval, other)).status == "cancelled"


async def test_requests_left_open_by_ended_runs_are_closed_later(approval_env, factory):
    ended_id, ended_approval = await _run_to_step(factory)
    _, waiting_approval = await _run_to_step(factory)
    async with factory() as session:
        (await session.get(ChainExecution, ended_id)).status = "failed"
        await session.commit()
    await _sweep(factory)
    async with factory() as session:
        assert (await session.get(ToolApproval, ended_approval)).status == "cancelled"
        assert (await session.get(ToolApproval, waiting_approval)).status == "pending"


async def _waiting_agent_run(factory):
    from shared.services.agent_executor import AgentExecutorService

    async with factory() as session:
        agent = await _agent(session)
        result = await AgentExecutorService(session).execute_agent(str(agent.id), {"message": "delete"})
    return result.execution_id, uuid.UUID(result.output_data["approval"]["id"])


async def test_waiting_agent_run_can_be_stopped(approval_env, factory):
    from shared.services.agent_executor import AgentExecutorService

    execution_id, approval_id = await _waiting_agent_run(factory)
    async with factory() as session:
        assert await AgentExecutorService(session).stop_agent_execution(execution_id)
        assert not await AgentExecutorService(session).stop_agent_execution(execution_id)
    async with factory() as session:
        assert (await session.get(AgentExecution, uuid.UUID(execution_id))).status == "cancelled"
        assert (await session.get(ToolApproval, approval_id)).status == "cancelled"


async def test_a_run_stopped_right_after_the_approval_does_not_run_the_tool(approval_env, factory):
    from shared.services.agent_executor import AgentExecutorService

    execution_id, approval_id = await _waiting_agent_run(factory)
    async with factory() as session:
        await ToolApprovalService(session).decide(approval_id, SimpleNamespace(id=uuid.uuid4()), approve=True)
        assert await AgentExecutorService(session).stop_agent_execution(execution_id)
    await resume_run(approval_id)
    assert FakeRegistry.calls == []
    async with factory() as session:
        assert (await session.get(AgentExecution, uuid.UUID(execution_id))).status == "cancelled"


@pytest.mark.parametrize("stop_the_step", [False, True])
async def test_cancelling_a_workflow_ends_its_waiting_agent_step(approval_env, factory, stop_the_step):
    from shared.services.agent_executor import AgentExecutorService
    from shared.services.chain_orchestrator import ChainOrchestratorService

    async with factory() as session:
        agent = await _agent(session)
        chain = Chain(name="Flow", status=ChainStatus.ACTIVE)
        session.add(chain)
        await session.flush()
        session.add(ChainNode(chain_id=chain.id, node_id="a", node_type=ChainNodeType.AGENT, label="a",
                              agent_id=agent.id, config={}))
        await session.commit()
        orchestrator = ChainOrchestratorService(session_maker=factory)
        execution = await orchestrator.execute_chain(session, chain.id, {"message": "x"})
        step_run = execution.node_results["a"]["agent_execution_id"]
        if stop_the_step:
            assert await AgentExecutorService(session).stop_agent_execution(step_run)
            assert not await AgentExecutorService(session).stop_agent_execution(step_run)
        else:
            await orchestrator.cancel_execution(session, execution.id)
    async with factory() as session:
        assert (await session.get(AgentExecution, uuid.UUID(step_run))).status == "cancelled"
        run = await session.get(ChainExecution, execution.id)
        assert run.status == "cancelled"
        assert run.error_message == ("The step a was stopped, so the workflow stopped." if stop_the_step else None)


# ------------------------------------------------------------------ edits, restarts and races while a run waits


async def test_a_run_fails_when_the_step_it_waits_at_was_removed(approval_env, factory):
    """It used to end as completed, even when the reviewer rejected the step."""
    execution_id, approval_id = await _run_to_step(factory)
    async with factory() as session:
        await session.execute(update(ChainNode).where(ChainNode.node_id == "check").values(node_id="review"))
        await session.execute(update(ChainEdge).where(ChainEdge.edge_id == "e1").values(target_node_id="review"))
        await session.execute(update(ChainEdge).where(ChainEdge.edge_id == "e2").values(source_node_id="review"))
        await session.commit()
    await _decide_and_resume(factory, approval_id, False)
    async with factory() as session:
        execution = await session.get(ChainExecution, execution_id)
        assert execution.status == "failed"
        assert "changed while this run was waiting" in execution.error_message and "check" in execution.error_message


@pytest.mark.parametrize("source, status", [("start", "failed"), ("check", "completed")])
async def test_a_step_added_while_a_run_waits(approval_env, factory, source, status):
    """After the waiting step it simply runs. After a finished one it never would."""
    execution_id, approval_id = await _run_to_step(factory)
    async with factory() as session:
        chain_id = (await session.get(ChainExecution, execution_id)).chain_id
        session.add(ChainNode(chain_id=chain_id, node_id="new", node_type=ChainNodeType.PARALLEL_SPLIT, label="new"))
        session.add(ChainEdge(chain_id=chain_id, edge_id="n1", source_node_id=source, target_node_id="new"))
        session.add(ChainEdge(chain_id=chain_id, edge_id="n2", source_node_id="new", target_node_id="end"))
        await session.commit()
    await _decide_and_resume(factory, approval_id, True)
    async with factory() as session:
        execution = await session.get(ChainExecution, execution_id)
        assert execution.status == status
        assert ("new" in execution.completed_nodes) == (status == "completed")


async def test_a_restart_right_after_a_step_asked_does_not_ask_twice(approval_env, factory):
    from shared.services.chain_orchestrator import ChainOrchestratorService

    async with factory() as session:
        chain = await _step_chain(session)
        orchestrator = ChainOrchestratorService(session_maker=factory)
        execution = await orchestrator.create_execution(session, chain.id, {"message": "x"})
        first = await ToolApprovalService(session).create_step_request(
            label="check", data={"message": "x"}, instructions=None, chain_execution_id=execution.id,
            chain_node_id="check", user_id=None,
        )
        await session.commit()  # the backend stops before the workflow notes that it waits
    await orchestrator.resume_interrupted(execution.id)
    async with factory() as session:
        assert (await session.execute(select(ToolApproval.id))).scalars().all() == [first.id]
    await _decide_and_resume(factory, first.id, True)
    async with factory() as session:
        assert (await session.get(ChainExecution, execution.id)).status == "completed"


async def test_a_decision_is_picked_up_when_the_backend_stops_as_the_run_pauses(approval_env, factory):
    execution_id, approval_id = await _run_to_step(factory)

    async def set_status(status):
        async with factory() as session:
            await session.execute(update(ChainExecution).values(status=status))
            await session.commit()

    await set_status("running")  # another branch still runs when the decision comes in
    await _decide_and_resume(factory, approval_id, True)
    await set_status("awaiting_approval")  # the run pauses, then the backend stops before looking for decisions

    assert await _sweep(factory, min_age_seconds=-1) == 1
    async with factory() as session:
        assert (await session.get(ChainExecution, execution_id)).status == "completed"
        assert (await session.get(ToolApproval, approval_id)).resumed_at is not None
    assert await _sweep(factory, min_age_seconds=-1) == 0


async def test_expiry_does_not_overwrite_a_decision(approval_env, factory):
    _, approval_id = await _run_to_step(factory)
    async with factory() as listing:
        stale = await listing.get(ToolApproval, approval_id)  # read just before the decision
        await listing.commit()
        async with factory() as session:
            await ToolApprovalService(session).decide(approval_id, SimpleNamespace(id=uuid.uuid4()), approve=True)
            await session.execute(update(ToolApproval).values(expires_at=datetime.now(timezone.utc) - timedelta(seconds=1)))
            await session.commit()
        stale.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        await ToolApprovalService(listing)._expire_if_overdue(stale)
    async with factory() as session:
        assert (await session.get(ToolApproval, approval_id)).status == "approved"


# ------------------------------------------------------------------ expiry and malformed answers


async def test_an_expired_request_moves_its_run_on_in_the_next_check(approval_env, factory):
    execution_id, approval_id = await _run_to_step(factory)
    async with factory() as session:
        (await session.get(ToolApproval, approval_id)).expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        await session.commit()
    assert await _sweep(factory) == 1
    async with factory() as session:
        run = await session.get(ChainExecution, execution_id)
        assert run.status == "cancelled" and "in time" in run.error_message
    assert await _sweep(factory) == 0


async def test_a_fresh_decision_is_left_to_whoever_made_it(approval_env, factory):
    _, approval_id = await _run_to_step(factory)
    async with factory() as session:
        await ToolApprovalService(session).decide(approval_id, SimpleNamespace(id=uuid.uuid4()), approve=True)
    assert await _sweep(factory) == 0


async def test_the_lifecycle_manager_checks_for_expired_requests(monkeypatch):
    from shared.services import tool_approval
    from shared.services.agent_executor import AgentLifecycleManager

    checks = []
    checked_again = asyncio.Event()

    async def check():
        checks.append(1)
        if len(checks) == 1:
            raise RuntimeError("database away")
        checked_again.set()

    monkeypatch.setattr(tool_approval, "resume_decided_runs", check)
    monkeypatch.setattr(tool_approval, "CHECK_SECONDS", 0)
    loop = asyncio.create_task(AgentLifecycleManager()._approvals_loop())
    await asyncio.wait_for(checked_again.wait(), 5)
    loop.cancel()


@pytest.mark.parametrize("answers", [
    5, "text", {"name": "x"}, [1, None], [{"name": "x"}], [{"value": 1, "label": "L"}], [{"name": [], "label": "L", "value": 1}],
])
async def test_malformed_answers_in_a_runs_input_do_not_fail_a_step(approval_env, factory, answers):
    from shared.services.chain_orchestrator import ChainOrchestratorService

    data = {"message": "x", "approval": {"answers": answers}}
    assert ChainOrchestratorService._with_answers(data) == data

    async with factory() as session:
        chain = await _step_chain(session)
        execution = await ChainOrchestratorService(session_maker=factory).execute_chain(session, chain.id, data)
        approval_id = uuid.UUID(execution.node_results["check"]["approval"]["id"])
    await _decide_and_resume(factory, approval_id, True)
    async with factory() as session:
        run = await session.get(ChainExecution, execution.id)
        assert run.status == "completed"
        assert "answers" not in run.output_data["approval"]
