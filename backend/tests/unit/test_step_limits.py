"""Timeouts and retries of workflow steps (shared/services/step_limits.py)."""

import asyncio
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from sqlalchemy import select

from shared.models.chain import ChainExecution, ChainExecutionLog, ChainNode, ChainNodeType
from shared.models.tool_approval import ToolApproval
from shared.services import run_recovery
from shared.services.agent_executor import AgentExecutorService
from shared.services.chain_orchestrator import ChainOrchestratorService, ChainValidationError
from shared.services.llm_providers.base import LLMAuthenticationError, LLMConnectionError
from shared.services.step_limits import StepLimits, StepLimitsError, parse_step_limits

from tests.unit import test_run_recovery as base
from tests.unit.test_run_recovery import _agent, _chain, _checkpoints, _crash, _only, _recover, _start_chain

# The same database, fake model and fake tool as the restart tests.
async_engine, factory, env = base.async_engine, base.factory, base.env


class Trouble:
    """Makes the model fail, or hang, at chosen calls (counted from 1)."""

    def __init__(self, fail=(), hang=(), error=None):
        self.fail, self.hang, self.count = set(fail), set(hang), 0
        self.error = error or LLMConnectionError("model unreachable", "openai")

    async def meet(self):
        self.count += 1
        if self.count in self.hang:
            await asyncio.Event().wait()
        if self.count in self.fail:
            raise self.error


@pytest.fixture
def trouble():
    holder = SimpleNamespace(now=Trouble())
    generate, respond = base.FakeLLM.generate, base.FakeLLM.generate_response

    async def troubled_generate(self, *args, **kwargs):
        await holder.now.meet()
        return await generate(self, *args, **kwargs)

    async def troubled_respond(self, *args, **kwargs):
        await holder.now.meet()
        return await respond(self, *args, **kwargs)

    with patch.object(base.FakeLLM, "generate", troubled_generate), \
         patch.object(base.FakeLLM, "generate_response", troubled_respond):
        yield holder


async def _workflow(factory, config, tools=("send",)):
    async with factory() as session:
        agent = await _agent(session, tools)
        chain = await _chain(session, {"start": ChainNodeType.START, "a": agent}, [("start", "a")])
        node = (await session.execute(select(ChainNode).where(ChainNode.node_id == "a"))).scalar_one()
        node.config = {"retryDelay": 0, **config}
        await session.commit()
        return chain.id


async def _run(factory, chain_id):
    task = await _start_chain(factory, chain_id)
    await asyncio.wait_for(asyncio.gather(task, return_exceptions=True), 10)
    return await _only(factory, ChainExecution)


async def _retries(factory):
    async with factory() as session:
        rows = await session.execute(
            select(ChainExecutionLog.message).where(ChainExecutionLog.event_type == "node_retry"))
        return list(rows.scalars())


# ------------------------------------------------------------------ settings


@pytest.mark.parametrize("config, expected", [
    (None, StepLimits()),
    ({"timeout": "", "retryAttempts": None}, StepLimits()),
    ({"timeout": 0}, StepLimits()),
    ({"timeout": 90, "retryAttempts": 2, "retryDelay": 0}, StepLimits(90, 2, 0)),
])
def test_settings(config, expected):
    assert parse_step_limits(config) == expected


@pytest.mark.parametrize("config", [
    {"timeout": -1}, {"timeout": "30"}, {"timeout": True}, {"timeout": float("nan")},
    {"retryAttempts": 6}, {"retryAttempts": 1.5}, {"retryAttempts": -1}, {"retryDelay": 61}, {"retryDelay": "x"},
])
async def test_unusable_settings_stop_the_run_before_it_starts(factory, config):
    with pytest.raises(StepLimitsError):
        parse_step_limits(config)
    if config.get("timeout") != config.get("timeout"):
        return  # NaN can't be stored
    chain_id = await _workflow(factory, config)
    async with factory() as session:
        with pytest.raises(ChainValidationError, match="Agent node a: "):
            await ChainOrchestratorService(session_maker=factory).execute_chain(session, chain_id, {"message": "go"})


# ------------------------------------------------------------------ retries


async def test_without_retries_a_failed_step_is_not_repeated(factory, trouble):
    trouble.now = Trouble(fail=[1])
    run = await _run(factory, await _workflow(factory, {}))
    assert run.node_results["a"]["output"] == {
        "error": True, "error_message": "[openai] model unreachable", "status": "failed"}
    assert trouble.now.count == 1 and await _retries(factory) == []


async def test_a_step_without_tools_starts_again(factory, trouble):
    trouble.now = Trouble(fail=[1, 2])
    run = await _run(factory, await _workflow(factory, {"retryAttempts": 2}, tools=()))
    assert run.node_results["a"]["output"]["content"] == "echo(go)"
    assert [m[:31] for m in await _retries(factory)] == [
        "Node a failed (attempt 1 of 3):", "Node a failed (attempt 2 of 3):"]
    assert await _checkpoints(factory) == 0


async def test_a_retry_keeps_the_results_of_tool_calls(factory, trouble):
    trouble.now = Trouble(fail=[3, 4])  # both mails are out when the model fails
    run = await _run(factory, await _workflow(factory, {"retryAttempts": 2}))
    content = run.node_results["a"]["output"]["content"]
    assert "ann" in content and "bob" in content and "interrupted" not in content
    assert base.world.sent == ["ann", "bob"]
    # Three answered calls of 10 tokens, each counted once, for the step and the workflow.
    assert run.node_results["a"]["usage"]["tokens_used"] == 30
    assert run.node_results["__spend__"]["tokens_used"] == 30


async def test_retries_run_out(factory, trouble):
    trouble.now = Trouble(fail=range(1, 9))
    run = await _run(factory, await _workflow(factory, {"retryAttempts": 2}))
    assert run.node_results["a"]["output"]["error_message"] == "[openai] model unreachable"
    assert trouble.now.count == 3


async def test_earlier_attempts_count_towards_the_step_budget(factory, trouble):
    trouble.now = Trouble(fail=[2])
    run = await _run(factory, await _workflow(factory, {"retryAttempts": 5, "max_total_tokens": 20}))
    assert "Token budget exceeded" in run.node_results["a"]["output"]["error_message"]
    assert len(await _retries(factory)) == 1  # running out of budget is not retried


async def test_a_retry_that_fails_early_keeps_the_earlier_usage(factory, trouble):
    trouble.now = Trouble(fail=[2])
    resolve, calls = AgentExecutorService._resolve_model, []

    async def broken_second(self, *args, **kwargs):
        calls.append(1)
        if len(calls) == 2:
            raise RuntimeError("no credentials")
        return await resolve(self, *args, **kwargs)

    with patch.object(AgentExecutorService, "_resolve_model", broken_second):
        run = await _run(factory, await _workflow(factory, {"retryAttempts": 1}))
    assert run.node_results["a"]["output"]["error_message"] == "no credentials"
    assert run.node_results["a"]["usage"]["tokens_used"] == 10


async def test_errors_that_would_come_back_are_not_retried(factory, trouble):
    trouble.now = Trouble(fail=[1], error=LLMAuthenticationError("bad key", "openai"))
    run = await _run(factory, await _workflow(factory, {"retryAttempts": 3}))
    assert run.node_results["a"]["output"]["error_message"] == "[openai] bad key"
    assert trouble.now.count == 1


# ------------------------------------------------------------------ timeouts


async def test_a_slow_step_times_out(factory, trouble):
    trouble.now = Trouble(hang=[1])
    run = await _run(factory, await _workflow(factory, {"timeout": 1}))
    assert run.node_results["a"]["output"]["error_message"] == "The step timed out after 1 seconds"
    assert run.status == "completed" and await _checkpoints(factory) == 0


async def test_a_timed_out_step_is_retried(factory, trouble):
    trouble.now = Trouble(hang=[2])
    run = await _run(factory, await _workflow(factory, {"timeout": 1, "retryAttempts": 1}))
    assert "bob" in run.node_results["a"]["output"]["content"]
    assert base.world.sent == ["ann", "bob"]


async def test_a_tool_call_cut_off_by_the_timeout_is_not_repeated(factory):
    base.world.hang_on = ("tool", "bob")
    run = await _run(factory, await _workflow(factory, {"timeout": 1, "retryAttempts": 1}))
    assert base.world.sent == ["ann", "bob"]
    assert "its result was lost" in run.node_results["a"]["output"]["content"]


async def test_a_timeout_does_not_cut_off_saving_the_result(factory):
    write = run_recovery.AgentCheckpointer.finish

    async def slow_finish(self, *args, **kwargs):
        await asyncio.sleep(1.3)
        return await write(self, *args, **kwargs)

    with patch.object(run_recovery.AgentCheckpointer, "finish", slow_finish):
        run = await _run(factory, await _workflow(factory, {"timeout": 1}, tools=()))
    assert run.node_results["a"]["output"]["content"] == "echo(go)"


async def test_a_timeout_while_saving_is_not_taken_for_the_steps(factory):
    async with factory() as session:
        executor = AgentExecutorService(session)
        with patch.object(executor, "_execute_agent_logic_traced", side_effect=TimeoutError("database")):
            with pytest.raises(TimeoutError, match="database"):
                await executor._run_within_deadline(SimpleNamespace(step_timeout_seconds=None), None)


async def test_a_timeout_in_a_database_call_rolls_back(factory):
    failed, calls = AgentExecutorService._failed_result, []

    async def broken_first(self, *args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("Can't reconnect until invalid transaction is rolled back")
        return await failed(self, *args, **kwargs)

    base.world.hang_on = ("model", "go")
    with patch.object(AgentExecutorService, "_failed_result", broken_first):
        run = await _run(factory, await _workflow(factory, {"timeout": 1}))
    assert "timed out" in run.node_results["a"]["output"]["error_message"] and len(calls) == 2


# ------------------------------------------------------------------ restarts, approvals, cancelling


async def test_a_restart_does_not_start_the_attempts_again(factory, trouble):
    trouble.now = Trouble(fail=[1, 3, 4])
    base.world.hang_on = ("model", "go")  # the second attempt hangs until the crash
    await _start_chain(factory, await _workflow(factory, {"retryAttempts": 2}))
    await _crash(factory)
    await _recover(factory)

    run = await _only(factory, ChainExecution)
    assert run.node_results["a"]["output"]["error_message"] == "[openai] model unreachable"
    # Attempt 1, attempt 2 twice (the crash), attempt 3.
    assert trouble.now.count == 4 and len(await _retries(factory)) == 2


async def test_a_restart_between_attempts_carries_on(factory, trouble):
    trouble.now = Trouble(fail=[3])
    chain_id = await _workflow(factory, {"retryAttempts": 1})

    async def hang(self, *args, **kwargs):
        base.world.reached.set()
        await asyncio.Event().wait()

    with patch.object(AgentExecutorService, "retry_step", hang):
        await _start_chain(factory, chain_id)
        await _crash(factory)
    await _recover(factory)

    run = await _only(factory, ChainExecution)
    assert run.status == "completed" and "bob" in run.node_results["a"]["output"]["content"]
    assert base.world.sent == ["ann", "bob"]


async def test_a_cancelled_run_is_not_retried(factory, trouble):
    trouble.now = Trouble(fail=[1])
    chain_id = await _workflow(factory, {"retryAttempts": 3})
    retry = AgentExecutorService.retry_step

    async def cancel_first(self, *args, **kwargs):
        async with factory() as session:
            run_id = (await session.execute(select(ChainExecution.id))).scalar_one()
            await ChainOrchestratorService(session_maker=factory).cancel_execution(session, run_id)
        return await retry(self, *args, **kwargs)

    with patch.object(AgentExecutorService, "retry_step", cancel_first):
        run = await _run(factory, chain_id)
    assert run.status == "cancelled" and trouble.now.count == 1


async def test_unusable_settings_saved_while_waiting_stop_the_run_before_the_approved_call(factory):
    with patch.object(base.FakeRegistry, "__init__", autospec=True) as init:
        def needs_approval(self, *args, **kwargs):
            self.tool = SimpleNamespace(
                id=None, name="send", description="Send a mail", requires_approval=True,
                input_schema=base.SEND.input_schema, tool_type="custom")
        init.side_effect = needs_approval
        run = await _run(factory, await _workflow(factory, {}))
        assert run.status == "awaiting_approval"
        async with factory() as session:
            (await session.execute(select(ChainNode).where(ChainNode.node_id == "a"))).scalar_one().config = {
                "retryAttempts": 9}
            (await session.execute(select(ToolApproval))).scalar_one().status = "approved"
            await session.commit()
        await ChainOrchestratorService(session_maker=factory).resume_execution(run.id)
    assert (await _only(factory, ChainExecution)).status == "failed" and base.world.sent == []


async def test_a_step_that_fails_after_an_approval_is_retried(factory, trouble):
    """The approved call runs once, and the wait doesn't count towards the timeout."""
    trouble.now = Trouble(fail=[2])
    chain_id = await _workflow(factory, {"retryAttempts": 1, "timeout": 1})

    with patch.object(base.FakeRegistry, "__init__", autospec=True) as init:
        def needs_approval(self, *args, **kwargs):
            self.tool = SimpleNamespace(
                id=None, name="send", description="Send a mail", requires_approval=True,
                input_schema=base.SEND.input_schema, tool_type="custom")
        init.side_effect = needs_approval
        run = await _run(factory, chain_id)
        assert run.status == "awaiting_approval"
        await asyncio.sleep(1.1)
        for recipient in ("ann", "bob"):
            async with factory() as session:
                approval = (await session.execute(
                    select(ToolApproval).where(ToolApproval.status == "pending"))).scalar_one()
                assert approval.arguments == {"to": recipient}
                approval.status = "approved"
                await session.commit()
            await ChainOrchestratorService(session_maker=factory).resume_execution(run.id)

    run = await _only(factory, ChainExecution)
    assert run.status == "completed" and "bob" in run.node_results["a"]["output"]["content"]
    assert base.world.sent == ["ann", "bob"]
    assert len(await _retries(factory)) == 1


async def test_a_local_tool_process_is_killed_when_its_run_is_cut_off(tmp_path):
    from shared.services import custom_tool_sandbox as sandbox

    done = tmp_path / "done"
    code = f"import time\ndef execute(inputs, context=None):\n    time.sleep(1.5)\n    open({str(done)!r}, 'w').close()\n"
    with patch.object(sandbox, "_kill", wraps=sandbox._kill) as kill:
        with pytest.raises(TimeoutError):
            async with asyncio.timeout(0.7):
                await sandbox.run_tool_code(code, {}, {}, 10)
    kill.assert_called_once()
    await asyncio.sleep(1.5)
    assert not done.exists()
