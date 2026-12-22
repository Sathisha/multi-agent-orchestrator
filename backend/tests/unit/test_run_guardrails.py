"""Guardrail decisions of a run, read back from the audit log (services/run_guardrails.py)."""

import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from shared.api.agent_executor import get_agent_run_guardrails
from shared.api.v1.endpoints.chains import get_chain_run_guardrails
from shared.models.agent import AgentExecution
from shared.models.audit import AuditLog
from shared.models.chain import ChainExecution
from shared.services.tool_approval import ToolApprovalService, resume_run

# ruff: noqa: F811  (the imported fixtures are also test arguments)
# factory and fakes are fixtures: workflow runs on SQLite with a fake model.
from .test_workflow_cost_budget import _chain, _run, factory, fakes  # noqa: F401


def _row(correlation_id, stage="input", action="allow", minutes=0, **details):
    return AuditLog(
        event_type="guardrail_checked" if action == "allow" else "guardrail_triggered",
        event_id=str(uuid.uuid4()),
        correlation_id=str(correlation_id),
        timestamp=datetime(2026, 12, 1, tzinfo=timezone.utc) + timedelta(minutes=minutes),
        action=f"guardrail_{stage}",
        details={"stage": stage, "label": "x", "action": action, "categories": [], "verdicts": [], **details},
    )


async def _agent_run(session):
    run = AgentExecution(id=uuid.uuid4(), agent_id=uuid.uuid4(), status="completed")
    session.add(run)
    await session.commit()
    return run


async def test_agent_run_lists_its_own_checks_in_order(factory):
    async with factory() as session:
        run = await _agent_run(session)
        tool_row = _row(run.id, minutes=3)
        tool_row.event_type = "tool_executed"
        session.add_all([
            _row(run.id, "output", minutes=2),
            _row(run.id, "context", "block", minutes=1, categories=["prompt_injection"]),
            _row(run.id, "input"),
            _row(uuid.uuid4(), "input"),  # another run
            tool_row,  # the same run, not a guardrail check
        ])
        await session.commit()
        decisions = (await get_agent_run_guardrails(run.id, session)).decisions
    assert [(d.stage, d.action) for d in decisions] == [("input", "allow"), ("context", "block"), ("output", "allow")]
    assert decisions[1].categories == ["prompt_injection"]


async def test_checks_saved_with_one_timestamp_are_ordered_by_stage(factory):
    async with factory() as session:
        run = await _agent_run(session)
        session.add_all([_row(run.id, stage) for stage in ("output", "context", "input")])
        await session.commit()
        decisions = (await get_agent_run_guardrails(run.id, session)).decisions
    assert [d.stage for d in decisions] == ["input", "context", "output"]


async def test_the_reason_is_not_returned(factory):
    """It can quote a document or memory that the reader has no access to."""
    async with factory() as session:
        run = await _agent_run(session)
        session.add(_row(run.id, "context", "block", verdicts=[
            {"provider": "rules", "action": "block", "reason": "pattern: 'secret text'", "error": False}
        ]))
        await session.commit()
        response = await get_agent_run_guardrails(run.id, session)
    assert response.decisions[0].providers[0].provider == "rules"
    assert "secret text" not in response.model_dump_json()


async def test_unknown_runs_answer_404(factory):
    async with factory() as session:
        for endpoint in (get_agent_run_guardrails, get_chain_run_guardrails):
            with pytest.raises(HTTPException) as exc:
                await endpoint(uuid.uuid4(), session)
            assert exc.value.status_code == 404


async def test_workflow_run_lists_the_checks_of_each_step(factory):
    async with factory() as session:
        chain = await _chain(session, None, ("start>a", "a>b", "b>end"))
        other = await _chain(session, None, ("start>z", "z>end"))
    execution, _ = await _run(factory, chain)
    await _run(factory, other)

    async with factory() as session:
        decisions = (await get_chain_run_guardrails(execution.id, session)).decisions
    assert [(d.node_id, d.stage) for d in decisions] == [
        ("a", "input"), ("a", "output"), ("b", "input"), ("b", "output"),
    ]
    assert {d.action for d in decisions} == {"allow"}


async def test_checks_after_an_approval_belong_to_the_same_workflow_run(factory):
    async with factory() as session:
        chain = await _chain(session, None, ("start>a", "a>end"), tools="a")
    execution, _ = await _run(factory, chain)
    approval_id = uuid.UUID(execution.node_results["a"]["approval"]["id"])
    async with factory() as session:
        await ToolApprovalService(session).decide(approval_id, SimpleNamespace(id=uuid.uuid4()), approve=True)
    await resume_run(approval_id)

    async with factory() as session:
        assert (await session.get(ChainExecution, execution.id)).status == "completed"
        decisions = (await get_chain_run_guardrails(execution.id, session)).decisions
    assert [d.stage for d in decisions] == ["input", "context", "output"]
    assert decisions[1].label == "tool_result:delete_file[0]"
    assert {d.node_id for d in decisions} == {"a"}
