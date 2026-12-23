"""Approve or reject tool calls and workflow steps that wait for a person.

Mounted with tool.approve for reads and writes (shared/api/__init__.py).
See shared/services/tool_approval.py for how a run pauses and continues.
"""
import asyncio
import logging
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..api.auth import get_current_user
from ..database.connection import get_async_db
from ..models.agent import Agent
from ..models.chain import Chain, ChainExecution
from ..models.tool_approval import (
    ToolApproval,
    ToolApprovalDecision,
    ToolApprovalListResponse,
    ToolApprovalResponse,
    ToolApprovalStatus,
)
from ..models.user import User
from ..schemas.step_input import StepInputError
from ..services.tool_approval import (
    ApprovalConflict,
    ApprovalForbidden,
    ApprovalNotFound,
    ToolApprovalService,
    resume_run,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/tool-approvals", tags=["tool-approvals"])

# Resumes run after the response; keep references so they aren't collected.
_resume_tasks: set = set()


async def _responses(session: AsyncSession, approvals: list[ToolApproval]) -> list[ToolApprovalResponse]:
    agent_ids = {a.agent_id for a in approvals if a.agent_id}
    user_ids = {u for a in approvals for u in (a.requested_by, a.decided_by) if u}
    chain_run_ids = {a.chain_execution_id for a in approvals if a.chain_execution_id}
    agents = {}
    users = {}
    chains = {}
    if agent_ids:
        rows = await session.execute(select(Agent.id, Agent.name).where(Agent.id.in_(agent_ids)))
        agents = dict(rows.all())
    if user_ids:
        rows = await session.execute(select(User.id, User.email).where(User.id.in_(user_ids)))
        users = dict(rows.all())
    if chain_run_ids:
        rows = await session.execute(
            select(ChainExecution.id, Chain.name)
            .join(Chain, Chain.id == ChainExecution.chain_id)
            .where(ChainExecution.id.in_(chain_run_ids))
        )
        chains = dict(rows.all())
    out = []
    for approval in approvals:
        item = ToolApprovalResponse.model_validate(approval)
        item.agent_name = agents.get(approval.agent_id)
        item.chain_name = chains.get(approval.chain_execution_id)
        item.requested_by_email = users.get(approval.requested_by)
        item.decided_by_email = users.get(approval.decided_by)
        out.append(item)
    return out


@router.get("", response_model=ToolApprovalListResponse)
async def list_tool_approvals(
    status_filter: Optional[ToolApprovalStatus] = Query(None, alias="status"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_async_db),
):
    """Tool calls and workflow steps waiting for, or past, a decision. Newest first."""
    service = ToolApprovalService(session)
    items, total = await service.list_approvals(
        status_filter.value if status_filter else None, limit=limit, offset=offset
    )
    return ToolApprovalListResponse(items=await _responses(session, items), total=total)


@router.get("/{approval_id}", response_model=ToolApprovalResponse)
async def get_tool_approval(approval_id: UUID, session: AsyncSession = Depends(get_async_db)):
    approval = await ToolApprovalService(session).get(approval_id)
    if approval is None:
        raise HTTPException(status_code=404, detail="Approval not found")
    return (await _responses(session, [approval]))[0]


async def _decide(approval_id: UUID, approve: bool, body: Optional[ToolApprovalDecision],
                  session: AsyncSession, user: User) -> ToolApprovalResponse:
    service = ToolApprovalService(session)
    try:
        approval = await service.decide(approval_id, user, approve, body.reason if body else None, body.values if body else None)
    except ApprovalNotFound:
        raise HTTPException(status_code=404, detail="Approval not found")
    except ApprovalConflict as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    except StepInputError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except ApprovalForbidden as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))

    # The run carries on in the background; it can take as long as the run.
    task = asyncio.create_task(resume_run(approval.id))
    _resume_tasks.add(task)
    task.add_done_callback(_resume_tasks.discard)
    return (await _responses(session, [approval]))[0]


@router.post("/{approval_id}/approve", response_model=ToolApprovalResponse)
async def approve_tool_call(
    approval_id: UUID,
    body: Optional[ToolApprovalDecision] = None,
    session: AsyncSession = Depends(get_async_db),
    current_user: User = Depends(get_current_user),
):
    """Run the call, or pass the workflow step, and let the paused run continue.

    A step that asks for input (``kind`` is ``workflow_input``) takes the answers in
    ``values``, by field name. A field left out keeps its default; answers that don't
    fit the fields give a 422 and the step keeps waiting."""
    return await _decide(approval_id, True, body, session, current_user)


@router.post("/{approval_id}/reject", response_model=ToolApprovalResponse)
async def reject_tool_call(
    approval_id: UUID,
    body: Optional[ToolApprovalDecision] = None,
    session: AsyncSession = Depends(get_async_db),
    current_user: User = Depends(get_current_user),
):
    """Don't run the call; the run continues and the model is told it was rejected.

    A rejected workflow step stops the workflow, or continues it with the decision
    in its output when the step is set to ``on_reject: continue``."""
    return await _decide(approval_id, False, body, session, current_user)
