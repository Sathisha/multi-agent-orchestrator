"""Cost budget for a whole workflow run (Chain.max_cost_usd, model_router.WorkflowSpend)."""

import asyncio
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from pydantic import ValidationError
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.api.v1.endpoints.chains import create_chain, get_chain, update_chain
from shared.models.agent import Agent, AgentStatus, AgentType
from shared.models.chain import (
    Chain,
    ChainEdge,
    ChainExecution,
    ChainExecutionLog,
    ChainNode,
    ChainNodeType,
    ChainStatus,
)
from shared.models.tool_approval import ToolApproval
from shared.schemas.chain import ChainCreateRequest, ChainUpdateRequest, chain_run_usage
from shared.services.agent_executor import AgentExecutionContext, AgentExecutorService
from shared.services.chain_orchestrator import (
    ChainCostBudgetError,
    ChainExecutionError,
    ChainOrchestratorService,
    ChainValidationError,
)
from shared.services.model_router import CostUnknown, RunModels, WorkflowCostBudgetExceeded, WorkflowSpend
from shared.services.tool_approval import ToolApprovalService, resume_run

from .test_model_router import PRIMARY, _priced, _service
from .test_tool_approvals import TOOL_ID, FakeRegistry, _delete_call, _response as _tool_response


# ------------------------------------------------------------ shared spend


async def test_steps_share_one_budget():
    spend = WorkflowSpend(max_cost_usd=0.03)
    first = RunModels(_service(_priced("a", 10, 0.02)), workflow_spend=spend)
    second = RunModels(_service(_priced("b", 20, 0.02), _priced("never", 1, 0.02)), workflow_spend=spend)
    await first.generate([], PRIMARY)
    await second.generate([], PRIMARY)  # starts under budget, so it may cross it
    with pytest.raises(WorkflowCostBudgetExceeded, match=r"used \$0.04 of its \$0.03"):
        await second.generate([], PRIMARY)
    assert second.used_cost == 0.02  # a step still reports only its own cost
    assert spend.tokens == 30 and isinstance(spend.stopped_by, WorkflowCostBudgetExceeded)


async def test_unpriced_model_is_refused_before_it_is_called():
    service = _service(_priced("never", 1, 0.0))
    models = RunModels(service, workflow_spend=WorkflowSpend(max_cost_usd=1))
    with pytest.raises(CostUnknown, match="workflow's cost budget"):
        await models.generate([], PRIMARY.model_copy(update={"model": "no-such-model"}))
    service.generate.assert_not_awaited()


async def test_without_a_budget_spend_is_only_counted():
    spend = WorkflowSpend()
    models = RunModels(_service(_priced("a", 10, 0.02), _priced("b", 5, None), _priced("c", 5, 1)), workflow_spend=spend)
    for _ in range(3):
        await models.generate([], PRIMARY)
    assert spend.to_dict() == {"tokens_used": 20, "cost": None}


async def test_spending_before_a_pause_is_not_counted_twice():
    spend = WorkflowSpend(max_cost_usd=1, tokens=10, cost=0.02)
    models = RunModels(_service(_priced("a", 5, 0.01)), workflow_spend=spend)
    models.add_spent({"tokens": 10, "cost": 0.02})
    await models.generate([], PRIMARY)
    assert spend.tokens == 15 and spend.cost == pytest.approx(0.03)
    assert models.used_cost == pytest.approx(0.03)


def test_spend_is_not_saved_with_a_paused_run():
    from datetime import datetime

    spend = WorkflowSpend(max_cost_usd=1)
    context = AgentExecutionContext(
        execution_id="e", agent_id="a", input_data={}, config={}, started_at=datetime.utcnow(), workflow_spend=spend
    )
    assert context.workflow_spend is spend
    assert "workflow_spend" not in context.model_dump(mode="json")


def test_run_usage_prefers_the_runs_own_total():
    node_results = {"a": {"usage": {"tokens_used": 10, "cost": 0.01}}, "__spend__": {"tokens_used": 25, "cost": 0.03}}
    assert chain_run_usage(node_results) == (25, 0.03)


# ------------------------------------------------------------ workflow runs (SQLite)


class PricedLLM:
    """Every call costs $0.02 and 10 tokens. With tools, asks for the tool first."""

    calls = 0
    delay = 0.0

    def __init__(self, *args, **kwargs):
        pass

    async def _answer(self, **kwargs):
        PricedLLM.calls += 1
        await asyncio.sleep(PricedLLM.delay)
        response = _tool_response(**kwargs)
        response.usage.cost = 0.02
        return response

    async def generate(self, messages, agent_config, tools=None, tool_choice=None, credentials=None):
        if any(m.role == "tool" for m in messages):
            return await self._answer(content="done")
        return await self._answer(calls=[_delete_call()])

    async def generate_response(self, *args, **kwargs):
        return await self._answer(content="plain")


@pytest.fixture
def async_engine(isolated_engine):
    return isolated_engine


@pytest.fixture
def factory(async_engine):
    return lambda: AsyncSession(async_engine, expire_on_commit=False)


@pytest.fixture(autouse=True)
def fakes(factory, monkeypatch):
    monkeypatch.setattr(PricedLLM, "calls", 0)
    monkeypatch.setattr(PricedLLM, "delay", 0.0)
    FakeRegistry.calls = []
    with patch("shared.services.tool_executor.ToolRegistryService", FakeRegistry), \
         patch("shared.services.agent_executor.LLMService", PricedLLM), \
         patch("shared.services.agent_executor.AgentExecutorService._create_memory_service",
               AsyncMock(return_value=None)), \
         patch("shared.services.tool_approval._session_factory", return_value=factory):
        yield


async def _chain(session, budget, edges, tools=None, model="gpt-4o"):
    """A chain of agent steps named in ``edges`` ("start>a"); ``tools`` names the step that has a tool."""
    from shared.models.tool import Tool

    if tools and await session.get(Tool, TOOL_ID) is None:
        session.add(Tool(id=TOOL_ID, name=f"delete_file_{TOOL_ID.hex[:6]}", requires_approval=True))
    chain = Chain(name="Report", status=ChainStatus.ACTIVE, max_cost_usd=budget)
    session.add(chain)
    await session.flush()
    pairs = [edge.split(">") for edge in edges]
    for name in dict.fromkeys(n for pair in pairs for n in pair):
        agent = None
        if name not in ("start", "end"):
            agent = Agent(
                name=name, type=AgentType.CONVERSATIONAL, status=AgentStatus.ACTIVE, system_prompt="Write.",
                config={"llm_provider": "openai", "model_name": model, "memory_enabled": False},
                available_tools=["delete_file"] if name == tools else [],
            )
            session.add(agent)
            await session.flush()
        session.add(ChainNode(
            chain_id=chain.id, node_id=name, label=name, agent_id=agent.id if agent else None,
            node_type=ChainNodeType.AGENT if agent else ChainNodeType(name),
        ))
    for source, target in pairs:
        session.add(ChainEdge(chain_id=chain.id, edge_id=f"{source}-{target}",
                              source_node_id=source, target_node_id=target))
    await session.commit()
    return chain


async def _run(factory, chain, **kwargs):
    """Run the chain; returns (execution, error)."""
    error = None
    async with factory() as session:
        try:
            await ChainOrchestratorService(session_maker=factory).execute_chain(
                session, chain.id, {"message": "go"}, **kwargs
            )
        except ChainExecutionError as e:
            error = e
    async with factory() as session:
        execution = (await session.execute(
            select(ChainExecution).where(ChainExecution.chain_id == chain.id)
        )).scalar_one()
    return execution, error


SEQUENCE = ("start>a", "a>b", "b>c", "c>end")


async def test_workflow_stops_when_its_budget_is_used_up(factory):
    async with factory() as session:
        chain = await _chain(session, 0.04, SEQUENCE)
    execution, error = await _run(factory, chain)

    assert isinstance(error, ChainCostBudgetError)
    assert PricedLLM.calls == 2  # step c never called its model
    assert execution.status == "failed"
    assert execution.error_message == "Workflow cost budget exceeded: the run used $0.04 of its $0.04"
    assert execution.error_details == {"exception_type": "ChainCostBudgetError"}
    assert execution.completed_nodes == ["start", "a", "b"]
    assert execution.node_results["__states__"]["c"] == "FAILED"
    assert "budget exceeded" in execution.node_results["c"]["error"]
    assert chain_run_usage(execution.node_results) == (20, pytest.approx(0.04))
    async with factory() as session:
        failed = (await session.execute(
            select(ChainExecutionLog.node_id).where(ChainExecutionLog.event_type == "node_failed")
        )).scalars().all()
    assert failed == ["c"]


@pytest.mark.parametrize("budget", [None, 0.06])
async def test_workflow_within_budget_completes(factory, budget):
    async with factory() as session:
        chain = await _chain(session, budget, SEQUENCE)
    execution, error = await _run(factory, chain)
    # The last call reaches the budget, but no other call follows it.
    assert error is None and execution.status == "completed"
    assert chain_run_usage(execution.node_results) == (30, pytest.approx(0.06))


async def test_parallel_steps_share_the_budget(factory, monkeypatch):
    monkeypatch.setattr(PricedLLM, "delay", 0.05)  # both branches are in flight together
    async with factory() as session:
        chain = await _chain(session, 0.03, ("start>a", "start>b", "a>c", "b>c", "c>end"))
    execution, error = await _run(factory, chain)
    assert isinstance(error, ChainCostBudgetError)
    assert PricedLLM.calls == 2
    assert execution.node_results["__spend__"]["cost"] == pytest.approx(0.04)
    assert "c" not in execution.completed_nodes


@pytest.mark.parametrize("budget,status,calls", [(0.03, "failed", 2), (0.10, "completed", 3)])
async def test_spending_before_an_approval_counts_after_it(factory, budget, status, calls):
    """Step a spends $0.02, pauses for its tool, spends $0.02 more; then step b runs."""
    async with factory() as session:
        chain = await _chain(session, budget, ("start>a", "a>b", "b>end"), tools="a")
    execution, _ = await _run(factory, chain)
    assert execution.status == "awaiting_approval"
    assert execution.node_results["__spend__"] == {"tokens_used": 10, "cost": 0.02}

    approval_id = uuid.UUID(execution.node_results["a"]["approval"]["id"])
    async with factory() as session:
        approval = await session.get(ToolApproval, approval_id)
        assert "workflow_spend" not in approval.resume_state["context"]
        await ToolApprovalService(session).decide(approval_id, SimpleNamespace(id=uuid.uuid4()), approve=True)
    await resume_run(approval_id)

    async with factory() as session:
        execution = await session.get(ChainExecution, execution.id)
    assert (execution.status, PricedLLM.calls) == (status, calls)
    assert execution.node_results["__spend__"]["cost"] == pytest.approx(0.02 * calls)


async def test_unpriced_models_are_refused_before_the_run_starts(factory):
    async with factory() as session:
        chain = await _chain(session, 1.0, SEQUENCE, model="my-finetune")
        orchestrator = ChainOrchestratorService(session_maker=factory)
        result = await orchestrator.validate_chain(session, chain.id)
        assert len(result.errors) == 3 and "openai/my-finetune" in result.errors[0]
        with pytest.raises(ChainValidationError, match="known price"):
            await orchestrator.create_execution(session, chain.id, {"message": "go"})
        # The run's own model override decides, both ways.
        priced = {"llm_provider": "openai", "model_name": "gpt-4o"}
        assert (await orchestrator.validate_chain(session, chain.id, priced)).is_valid
        chain.max_cost_usd = None
        await session.commit()
        assert (await orchestrator.validate_chain(session, chain.id)).is_valid


@pytest.mark.parametrize("kwargs, message", [
    ({"model_override": {"model_name": "gpt-4o", "max_cost_usd": None}}, "can't set max_cost_usd"),
    ({"model_override": {"max_total_tokens": 0}}, "can't set max_total_tokens"),
    ({"variables": {"_model_override": {"max_cost_usd": None}}}, "reserved"),
])
async def test_starting_a_run_cannot_lift_an_agents_budget(factory, kwargs, message):
    async with factory() as session:
        chain = await _chain(session, None, SEQUENCE)
        orchestrator = ChainOrchestratorService(session_maker=factory)
        with pytest.raises(ChainValidationError, match=message):
            await orchestrator.create_execution(session, chain.id, {"message": "go"}, **kwargs)
        assert (await session.execute(select(ChainExecution))).first() is None

        # What the workflow and chat pages send still works.
        override = {"llm_provider": "openai", "model_name": "gpt-4o", "api_base": None}
        execution = await orchestrator.create_execution(
            session, chain.id, {"message": "go"}, variables={"x": 1}, model_override=override
        )
        assert execution.variables == {"x": 1, "_model_override": override}


async def test_steps_stop_when_the_run_ends(factory):
    """A step still waiting for its model when the run timed out used to go on in the background."""
    stopped = []

    async def hang(self, *args, **kwargs):
        try:
            await asyncio.sleep(20)
        except asyncio.CancelledError:
            stopped.append(True)
            raise

    async with factory() as session:
        chain = await _chain(session, None, ("start>a", "a>end"))
    with patch.object(PricedLLM, "generate_response", hang):
        execution, error = await _run(factory, chain, timeout_seconds=1)
    assert "timeout" in str(error) and execution.status == "failed"
    assert stopped == [True]


async def test_a_run_that_times_out_while_saving_fails(factory, monkeypatch):
    """The time limit can cut off the workflow's own database write, which spoils its transaction."""
    from shared.services import run_recovery

    original = run_recovery.fence
    fences = []

    async def fence(session, lease):
        await original(session, lease)
        fences.append(1)
        if len(fences) == 2:  # saving the first finished step
            execution = next(o for o in session if isinstance(o, ChainExecution))
            execution.execution_name = "saving"

            def cut_off(*args):
                raise asyncio.CancelledError()

            engine = session.sync_session.bind
            event.listen(engine, "before_cursor_execute", cut_off)
            try:
                await session.flush()
            except asyncio.CancelledError:
                event.remove(engine, "before_cursor_execute", cut_off)
                await asyncio.sleep(10)

    monkeypatch.setattr(run_recovery, "fence", fence)
    async with factory() as session:
        chain = await _chain(session, None, ("start>a", "a>end"))
    execution, error = await _run(factory, chain, timeout_seconds=0.3)
    assert execution.status == "failed" and "timeout" in execution.error_message


@pytest.mark.parametrize("blocked", [True, False])
async def test_a_blocked_or_waiting_agent_run_shows_what_it_spent(factory, blocked):
    from shared.services.guardrail_pipeline import GuardrailBlocked, GuardrailPipeline, GuardrailStage

    original = GuardrailPipeline.enforce

    async def enforce(self, text, stage, *args, **kwargs):
        decision = await original(self, text, stage, *args, **kwargs)
        if stage == GuardrailStage.OUTPUT:
            raise GuardrailBlocked(decision)
        return decision

    async with factory() as session:
        chain = await _chain(session, None, ("start>a", "a>end"), tools=None if blocked else "a")
        agent = (await session.execute(select(Agent))).scalars().one()
        with patch.object(GuardrailPipeline, "enforce", enforce):
            result = await AgentExecutorService(session).execute_agent(str(agent.id), {"message": "go"})
    assert result.status == ("blocked" if blocked else "awaiting_approval")
    assert (result.tokens_used, result.cost) == (10, 0.02)


# ------------------------------------------------------------ API


async def test_api_sets_keeps_and_removes_the_budget(factory):
    async with factory() as session:
        chain = await create_chain(ChainCreateRequest(name="Report", max_cost_usd=0.5), session)
        assert chain.max_cost_usd == 0.5
        renamed = await update_chain(chain.id, ChainUpdateRequest(name="Reports"), session)
        assert renamed.max_cost_usd == 0.5  # left out: unchanged
        await update_chain(chain.id, ChainUpdateRequest(max_cost_usd=None), session)
        assert (await get_chain(chain.id, session)).max_cost_usd is None


@pytest.mark.parametrize("value", [0, -1, 10_001, float("nan"), float("inf")])
def test_api_refuses_unusable_budgets(value):
    with pytest.raises(ValidationError):
        ChainUpdateRequest(max_cost_usd=value)
