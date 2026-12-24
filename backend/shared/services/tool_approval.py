"""Human approval for tool calls (tools marked requires_approval) and workflow steps.

Flow:

1. An agent calls a requires_approval tool. ToolGate finds no decision for
   that call and raises ToolApprovalRequired.
2. The agent executor stops the run (status ``awaiting_approval``) and
   records a ToolApproval with where the run stopped (``resume_state``).
   For a chain, the agent node and then the chain pause too.
3. A user with ``tool.approve`` approves or rejects it
   (shared/api/tool_approvals.py). ``resume_run`` then carries on in the
   background from its checkpoint, and ToolGate answers the decided call
   (an approved call runs once, its result is kept).
4. A rejected or expired call is not run; the model gets an error result
   saying so and finishes the run.
5. A request whose run is cancelled, or ends in another branch, before anyone
   decided is closed as ``cancelled`` (``close_requests``).

An approval step in a workflow (chain node of type ``approval``) uses the same
table, permission, expiry and resume: ``create_step_request`` records it and
the chain orchestrator routes on the decision. An input step (type ``input``)
does too: approving it means answering its fields, declining is a rejection.

Everything is in the database, so paused runs survive a restart, and
``resume_decided_runs`` (run by the lifecycle monitor) picks up decisions
whose resume never started.
"""

import asyncio
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..config.settings import get_settings
from ..models.audit import AuditEventType, AuditLog, AuditOutcome, AuditSeverity
from ..models.tool_approval import (
    AWAITING_APPROVAL,
    ApprovalKind,
    ToolApproval,
    ToolApprovalStatus,
    arguments_hash,
)
from ..schemas.step_input import StepInputError, StepInputField, check_answers, prefill
from . import run_recovery
from .agent_runtime import INTERRUPTED_CALL, ToolApprovalRequired

logger = logging.getLogger(__name__)

# How often overdue requests are expired and their runs carried on.
CHECK_SECONDS = 30
# Runs resume_decided_runs carries on at the same time, per process.
MAX_CONCURRENT_RESUMES = 5
_resuming: Dict[uuid.UUID, asyncio.Task] = {}

DECIDED = (
    ToolApprovalStatus.APPROVED.value,
    ToolApprovalStatus.REJECTED.value,
    ToolApprovalStatus.EXPIRED.value,
)


class ApprovalNotFound(Exception):
    pass


class ApprovalConflict(Exception):
    """The approval was already decided."""


class ApprovalForbidden(Exception):
    """The user may not decide this approval (self-approval is off)."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def approval_summary(approval: ToolApproval) -> Dict[str, Any]:
    """What a paused run's output says about the call it waits for."""
    fields = approval.input_fields
    return {
        **({"input_fields": [f.model_dump(mode="json") for f in fields]} if fields is not None else {}),
        "id": str(approval.id),
        "kind": approval.kind,
        "tool_name": approval.tool_name,
        "instructions": approval.instructions,
        "arguments": approval.arguments or {},
        "status": approval.status,
        "expires_at": approval.expires_at.isoformat() if approval.expires_at else None,
    }


def describe_waiting(approvals: List[Dict[str, Any]]) -> str:
    """What a paused run waits for, from its approval summaries.
    Completes the sentence "waiting for ..."."""
    def names(kind: ApprovalKind, fallback: str) -> List[str]:
        return sorted({
            a.get("tool_name") or fallback for a in approvals
            if a.get("kind", ApprovalKind.TOOL_CALL.value) == kind.value
        })

    tools = names(ApprovalKind.TOOL_CALL, "a tool")
    steps = names(ApprovalKind.WORKFLOW_STEP, "a step")
    inputs = names(ApprovalKind.WORKFLOW_INPUT, "a step")
    parts = []
    if tools or not (steps or inputs):
        parts.append(f"approval to run {', '.join(tools) or 'a tool'}")
    if steps:
        parts.append(f"approval at the workflow step {', '.join(steps)}")
    if inputs:
        parts.append(f"input at the workflow step {', '.join(inputs)}")
    return " and ".join(parts)


def not_run_result(approval: ToolApproval) -> Dict[str, Any]:
    """The tool result the model sees for a call that was not approved."""
    if approval.status == ToolApprovalStatus.EXPIRED.value:
        message = "Nobody approved this tool call in time, so it did not run."
    else:
        message = "A reviewer rejected this tool call, so it did not run."
        if approval.decision_reason:
            message += f" Reason: {approval.decision_reason}"
    return {"status": "error", "error": message, "approval_status": approval.status}


class ToolGate:
    """Decides, per call, whether a requires_approval tool may run in this run."""

    def __init__(self, session: AsyncSession, decided: Dict[Tuple[str, str], ToolApproval]):
        self.session = session
        self.decided = decided

    async def run(
        self,
        tool: Any,
        arguments: Dict[str, Any],
        execute: Callable[[Dict[str, Any]], Awaitable[Dict[str, Any]]],
    ) -> Dict[str, Any]:
        approval = self.decided.get((tool.name, arguments_hash(arguments)))
        if approval is None:
            raise ToolApprovalRequired(tool.name, arguments, str(getattr(tool, "id", "") or "") or None)
        if approval.status != ToolApprovalStatus.APPROVED.value:
            return not_run_result(approval)
        if approval.executed_at is not None and approval.result is not None:
            # A replayed run: the approved call already ran once.
            return approval.result
        if approval.executed_at is not None:
            # It started, but the backend went away before the result was kept.
            return dict(INTERRUPTED_CALL)
        # Recorded before the call, so an interrupted one is never run again.
        approval.executed_at = _now()
        await self.session.commit()
        try:
            result = await execute({
                "approval_id": str(approval.id),
                "approved_by": str(approval.decided_by) if approval.decided_by else None,
            })
        except Exception as e:
            logger.error(f"Approved tool {tool.name} failed: {e}", exc_info=True)
            result = {"status": "error", "error": str(e)}
        approval.result = run_recovery.drop_nul(result)
        await self.session.commit()
        return result


class ToolApprovalService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def decided_for_run(self, agent_execution_id: str) -> Dict[Tuple[str, str], ToolApproval]:
        rows = await self.session.execute(
            select(ToolApproval)
            .where(ToolApproval.agent_execution_id == str(agent_execution_id))
            .where(ToolApproval.status.in_(DECIDED))
            .order_by(ToolApproval.created_at)
        )
        return {(a.tool_name, a.arguments_hash): a for a in rows.scalars().all()}

    async def create_request(self, context: Any, request: ToolApprovalRequired,
                             resume_state: Dict[str, Any]) -> ToolApproval:
        """Record a call waiting for a person. Commits with the caller's next commit."""
        hours = get_settings().tool_approval.timeout_hours
        tool_id = None
        if request.tool_id:
            try:
                tool_id = uuid.UUID(str(request.tool_id))
            except ValueError:
                tool_id = None
        approval = ToolApproval(
            id=uuid.uuid4(),
            kind=ApprovalKind.TOOL_CALL.value,
            status=ToolApprovalStatus.PENDING.value,
            tool_id=tool_id,
            tool_name=request.tool_name,
            arguments=request.arguments,
            arguments_hash=arguments_hash(request.arguments),
            agent_id=_uuid_or_none(context.agent_id),
            agent_execution_id=str(context.execution_id),
            chain_execution_id=_uuid_or_none(getattr(context, "chain_execution_id", None)),
            chain_node_id=getattr(context, "chain_node_id", None),
            requested_by=_uuid_or_none(context.user_id),
            created_by=_uuid_or_none(context.user_id),
            expires_at=_now() + timedelta(hours=hours) if hours else None,
            resume_state=resume_state,
        )
        return await self._add_request(approval)

    async def create_step_request(self, *, label: str, data: Dict[str, Any], instructions: Optional[str],
                                  chain_execution_id: Any, chain_node_id: str, user_id: Any,
                                  timeout_hours: Optional[float] = None,
                                  fields: Optional[List[StepInputField]] = None) -> ToolApproval:
        """Record a workflow approval step waiting for a person, or an input step
        when ``fields`` are given. Commits with the caller's next commit.
        ``timeout_hours`` None uses the global setting, 0 never expires."""
        state = {}
        if fields is not None:
            state["fields"] = [f.model_dump(mode="json") for f in prefill(fields, data)]
        hours = get_settings().tool_approval.timeout_hours if timeout_hours is None else timeout_hours
        return await self._add_request(ToolApproval(
            id=uuid.uuid4(),
            kind=(ApprovalKind.WORKFLOW_STEP if fields is None else ApprovalKind.WORKFLOW_INPUT).value,
            status=ToolApprovalStatus.PENDING.value,
            tool_name=label,
            instructions=instructions or None,
            arguments=data,
            arguments_hash=arguments_hash(data),
            chain_execution_id=_uuid_or_none(chain_execution_id),
            chain_node_id=chain_node_id,
            requested_by=_uuid_or_none(user_id),
            created_by=_uuid_or_none(user_id),
            expires_at=_now() + timedelta(hours=hours) if hours else None,
            resume_state=state,
        ))

    async def step_request(self, chain_execution_id: Any, chain_node_id: str) -> Optional[ToolApproval]:
        """The request a workflow's approval or input step already made in this run, if any."""
        rows = await self.session.execute(
            select(ToolApproval)
            .where(ToolApproval.chain_execution_id == _uuid_or_none(chain_execution_id))
            .where(ToolApproval.chain_node_id == chain_node_id)
            .where(ToolApproval.kind != ApprovalKind.TOOL_CALL.value)
            .order_by(ToolApproval.created_at.desc())
        )
        return rows.scalars().first()

    async def _add_request(self, approval: ToolApproval) -> ToolApproval:
        # The run carries on from the stored state, so the hash has to match what is stored.
        approval.arguments = run_recovery.drop_nul(approval.arguments)
        approval.arguments_hash = arguments_hash(approval.arguments)
        approval.resume_state = run_recovery.drop_nul(approval.resume_state)
        self.session.add(approval)
        self.session.add(self._audit(
            approval, AuditEventType.TOOL_APPROVAL_REQUESTED, approval.requested_by,
            AuditOutcome.SUCCESS, f"{_subject(approval)} waits for {'approval' if approval.input_fields is None else 'input'}",
        ))
        await self.session.flush()
        return approval

    async def get(self, approval_id: uuid.UUID) -> Optional[ToolApproval]:
        return await self.session.get(ToolApproval, approval_id)

    async def list_approvals(self, status: Optional[str] = None, limit: int = 50,
                             offset: int = 0) -> Tuple[List[ToolApproval], int]:
        await self.expire_overdue()
        query = select(ToolApproval)
        count = select(func.count()).select_from(ToolApproval)
        if status:
            query = query.where(ToolApproval.status == status)
            count = count.where(ToolApproval.status == status)
        rows = await self.session.execute(
            query.order_by(ToolApproval.created_at.desc()).offset(offset).limit(limit)
        )
        total = (await self.session.execute(count)).scalar_one()
        return list(rows.scalars().all()), total

    async def decide(self, approval_id: uuid.UUID, user: Any, approve: bool,
                     reason: Optional[str] = None, values: Optional[Dict[str, Any]] = None) -> ToolApproval:
        """Approve or reject a pending call. The caller then starts resume_run.

        ``values`` are the answers to an input step; StepInputError if they don't fit its fields."""
        approval = await self.get(approval_id)
        if approval is None:
            raise ApprovalNotFound()
        await self._expire_if_overdue(approval)
        if approval.status != ToolApprovalStatus.PENDING.value:
            raise ApprovalConflict(f"This request is already {approval.status}")
        if (
            not get_settings().tool_approval.allow_self_approval
            and approval.requested_by is not None
            and approval.requested_by == getattr(user, "id", None)
        ):
            raise ApprovalForbidden("Someone other than the person who started the run has to decide")

        answers: Dict[str, Any] = {}
        if approve and approval.input_fields is not None:
            answers["result"] = check_answers(approval.input_fields, values)
        elif approve and values:
            raise StepInputError("This request doesn't ask for input")

        new_status = ToolApprovalStatus.APPROVED if approve else ToolApprovalStatus.REJECTED
        # Only one decision wins, even with two reviewers clicking at once.
        changed = await self.session.execute(
            update(ToolApproval)
            .where(ToolApproval.id == approval.id, ToolApproval.status == ToolApprovalStatus.PENDING.value)
            .values(status=new_status.value, decided_by=user.id, decided_at=_now(),
                    decision_reason=(reason or None), updated_by=user.id, **answers)
            .execution_options(synchronize_session=False)
        )
        if changed.rowcount != 1:
            await self.session.rollback()
            raise ApprovalConflict("This request was decided by someone else")
        self.session.add(self._audit(
            approval, AuditEventType.TOOL_APPROVAL_DECIDED, user.id, AuditOutcome.SUCCESS,
            f"{_subject(approval)} {new_status.value}",
            extra={
                "decision": new_status.value, "reason": reason or None,
                **({"answers_sha256": arguments_hash(answers["result"])} if answers else {}),
            },
        ))
        await self.session.commit()
        await self.session.refresh(approval)
        return approval

    async def expire_overdue(self) -> List[uuid.UUID]:
        """Mark pending calls past expires_at as expired. Returns their ids."""
        rows = await self.session.execute(
            select(ToolApproval)
            .where(ToolApproval.status == ToolApprovalStatus.PENDING.value)
            .where(ToolApproval.expires_at.is_not(None))
            .where(ToolApproval.expires_at < _now())
        )
        expired = []
        for approval in rows.scalars().all():
            await self._expire_if_overdue(approval, commit=False)
            expired.append(approval.id)
        if expired:
            await self.session.commit()
        return expired

    async def _expire_if_overdue(self, approval: ToolApproval, commit: bool = True) -> None:
        if (
            approval.status == ToolApprovalStatus.PENDING.value
            and approval.expires_at is not None
            and _aware(approval.expires_at) < _now()
        ):
            # Conditional: someone may have decided since the row was read.
            changed = await self.session.execute(
                update(ToolApproval)
                .where(ToolApproval.id == approval.id, ToolApproval.status == ToolApprovalStatus.PENDING.value)
                .values(status=ToolApprovalStatus.EXPIRED.value, decided_at=_now())
                .execution_options(synchronize_session=False)
            )
            await self.session.refresh(approval)
            if changed.rowcount != 1:
                return
            self.session.add(self._audit(
                approval, AuditEventType.TOOL_APPROVAL_DECIDED, None, AuditOutcome.FAILURE,
                f"{_subject(approval)} expired without a decision",
                extra={"decision": "expired"},
            ))
            if commit:
                await self.session.commit()

    async def close_requests(self, reason: str, *, chain_execution_id: Any = None,
                             agent_execution_id: Any = None) -> int:
        """Close what a run that has ended still waits for, and the paused agent runs
        behind it. Returns how many were closed. Commits with the caller."""
        from ..models.agent import AgentExecution

        query = select(ToolApproval).where(ToolApproval.status == ToolApprovalStatus.PENDING.value)
        if chain_execution_id is not None:
            query = query.where(ToolApproval.chain_execution_id == _uuid_or_none(chain_execution_id))
        else:
            query = query.where(ToolApproval.agent_execution_id == str(agent_execution_id))
        closed = 0
        for approval in (await self.session.execute(query)).scalars().all():
            changed = await self.session.execute(
                update(ToolApproval)
                .where(ToolApproval.id == approval.id, ToolApproval.status == ToolApprovalStatus.PENDING.value)
                .values(status=ToolApprovalStatus.CANCELLED.value, decided_at=_now(), decision_reason=reason)
                .execution_options(synchronize_session=False)
            )
            if changed.rowcount != 1:
                continue  # decided meanwhile
            closed += 1
            if approval.agent_execution_id:
                await self.session.execute(
                    update(AgentExecution)
                    .where(AgentExecution.id == approval.agent_execution_id)
                    .where(AgentExecution.status == AWAITING_APPROVAL)
                    .values(status="cancelled", error_message=reason, completed_at=datetime.utcnow())
                    .execution_options(synchronize_session=False)
                )
            self.session.add(self._audit(
                approval, AuditEventType.TOOL_APPROVAL_DECIDED, None, AuditOutcome.SUCCESS,
                f"{_subject(approval)} closed without a decision",
                extra={"decision": ToolApprovalStatus.CANCELLED.value, "reason": reason},
            ))
        return closed

    async def claim(self, approval_id: uuid.UUID, lease_run: Optional[Tuple[str, Dict[str, Any]]] = None) -> bool:
        """Mark a decided approval as being resumed. False if someone else did.

        ``lease_run`` (agent run id, resume state) leases the run in the same
        transaction, so a restart right after the claim doesn't lose it."""
        changed = await self.session.execute(
            update(ToolApproval)
            .where(ToolApproval.id == approval_id)
            .where(ToolApproval.status.in_(DECIDED))
            .where(ToolApproval.resumed_at.is_(None))
            .values(resumed_at=_now())
            .execution_options(synchronize_session=False)
        )
        if changed.rowcount == 1 and lease_run is not None:
            from ..models.agent import AgentExecution

            run_id, state = lease_run
            waiting = await self.session.execute(
                update(AgentExecution)
                .where(AgentExecution.id == run_id, AgentExecution.status == AWAITING_APPROVAL)
                .values(status="running")
                .execution_options(synchronize_session=False)
            )
            if waiting.rowcount != 1:
                await self.session.commit()  # stopped after the decision
                return False
            await run_recovery.begin(self.session, run_id, run_recovery.KIND_AGENT, state)
        await self.session.commit()
        return changed.rowcount == 1

    @staticmethod
    def _audit(approval: ToolApproval, event: AuditEventType, user_id: Optional[uuid.UUID],
               outcome: AuditOutcome, message: str, extra: Optional[Dict[str, Any]] = None) -> AuditLog:
        # Arguments may hold personal data; the audit row names the call only.
        details = {
            "approval_id": str(approval.id),
            "kind": approval.kind,
            "tool_id": str(approval.tool_id) if approval.tool_id else None,
            "tool_name": approval.tool_name,
            "arguments_sha256": approval.arguments_hash,
            "agent_id": str(approval.agent_id) if approval.agent_id else None,
            "agent_execution_id": approval.agent_execution_id,
            "chain_execution_id": str(approval.chain_execution_id) if approval.chain_execution_id else None,
            "chain_node_id": approval.chain_node_id,
            "requested_by": str(approval.requested_by) if approval.requested_by else None,
            **(extra or {}),
        }
        return AuditLog(
            event_type=event.value,
            event_id=str(uuid.uuid4()),
            correlation_id=approval.agent_execution_id or str(approval.chain_execution_id or ""),
            user_id=user_id,
            source_service="tool_approval",
            resource_type="workflow" if approval.is_workflow_step else "tool",
            resource_id=str(approval.tool_id) if approval.tool_id else None,
            resource_name=approval.tool_name,
            action="approval_requested" if event == AuditEventType.TOOL_APPROVAL_REQUESTED else "approval_decided",
            outcome=outcome.value,
            severity=AuditSeverity.MEDIUM.value,
            message=message,
            details=details,
            compliance_tags=["tool_approval"],
        )


def _subject(approval: ToolApproval) -> str:
    if approval.is_workflow_step:
        return f"Workflow step {approval.tool_name}"
    return f"Tool {approval.tool_name} call"


def _uuid_or_none(value: Any) -> Optional[uuid.UUID]:
    if value is None or value == "":
        return None
    if isinstance(value, uuid.UUID):
        return value
    try:
        return uuid.UUID(str(value))
    except ValueError:
        return None


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _session_factory():
    from ..database.connection import AsyncSessionLocal
    return AsyncSessionLocal


async def resume_run(approval_id: uuid.UUID, session_factory=None) -> None:
    """Carry on the run an approval paused, once it is decided. Safe to call twice."""
    session_factory = session_factory or _session_factory()
    async with session_factory() as session:
        service = ToolApprovalService(session)
        approval = await service.get(approval_id)
        if approval is None or approval.status not in DECIDED:
            return
        if approval.resumed_at is not None:
            return
        chain_execution_id = approval.chain_execution_id
        agent_execution_id = approval.agent_execution_id
        resume_state = approval.resume_state or {}
        if not chain_execution_id and not await service.claim(approval_id, (agent_execution_id, resume_state)):
            return

    lease = None
    resumed = False
    try:
        if chain_execution_id:
            from .chain_orchestrator import ChainOrchestratorService

            # Claims the chain itself, so two resumes can't both run it.
            orchestrator = ChainOrchestratorService(session_maker=session_factory)
            resumed = await orchestrator.resume_execution(chain_execution_id) is not None
        else:
            from .agent_executor import AgentExecutorService

            lease = run_recovery.held(agent_execution_id)
            if lease is not None:
                lease.task = asyncio.current_task()
            async with session_factory() as session:
                await AgentExecutorService(session).resume_after_approval(resume_state)
    except run_recovery.RunLeaseLost as e:
        logger.info(str(e))
    except Exception:
        logger.exception(f"Resuming the run paused by approval {approval_id} failed")
    finally:
        run_recovery.drop(lease)

    if chain_execution_id:
        # Only once the chain has taken the decision up (or is over). While other
        # branches run it hasn't: if the backend stopped then, the sweep below has to.
        async with session_factory() as session:
            if resumed or await _chain_has_ended(session, chain_execution_id):
                await ToolApprovalService(session).claim(approval_id)


async def _chain_has_ended(session: AsyncSession, chain_execution_id: uuid.UUID) -> bool:
    from ..models.chain import ChainExecution
    from .deletion import FINISHED

    status = await session.scalar(select(ChainExecution.status).where(ChainExecution.id == chain_execution_id))
    return status is None or status in FINISHED


async def _close_abandoned(service: ToolApprovalService) -> None:
    """Close requests of workflow runs that ended without closing them."""
    from ..models.chain import ChainExecution
    from .deletion import FINISHED

    rows = await service.session.execute(
        select(ToolApproval.chain_execution_id).distinct()
        .join(ChainExecution, ChainExecution.id == ToolApproval.chain_execution_id)
        .where(ToolApproval.status == ToolApprovalStatus.PENDING.value, ChainExecution.status.in_(FINISHED))
    )
    for run_id in rows.scalars().all():
        await service.close_requests("The workflow run ended", chain_execution_id=run_id)
    await service.session.commit()


async def resume_decided_runs(session_factory=None, min_age_seconds: int = 60) -> List[asyncio.Task]:
    """Expire overdue requests, and carry on in the background the runs of those and of
    decisions nobody picked up (for example after a restart). Returns the started tasks."""
    from ..models.chain import ChainExecution

    session_factory = session_factory or _session_factory()
    async with session_factory() as session:
        service = ToolApprovalService(session)
        await service.expire_overdue()
        await _close_abandoned(service)
        cutoff = _now() - timedelta(seconds=min_age_seconds)
        rows = await session.execute(
            select(ToolApproval.id)
            .outerjoin(ChainExecution, ChainExecution.id == ToolApproval.chain_execution_id)
            .where(ToolApproval.status.in_(DECIDED))
            .where(ToolApproval.resumed_at.is_(None))
            # Whoever decides also resumes the run, so give them time. Nobody does after an expiry.
            .where(or_(
                ToolApproval.status == ToolApprovalStatus.EXPIRED.value,
                func.coalesce(ToolApproval.decided_at, ToolApproval.created_at) < cutoff,
            ))
            # A workflow still running other branches looks for decisions itself when it pauses.
            .where(or_(ChainExecution.id.is_(None), ChainExecution.status.not_in(["pending", "running"])))
            .order_by(ToolApproval.decided_at)
        )
        ids = [i for i in rows.scalars().all() if i not in _resuming]
    started = []
    for approval_id in ids[:max(0, MAX_CONCURRENT_RESUMES - len(_resuming))]:
        task = asyncio.create_task(resume_run(approval_id, session_factory))
        _resuming[approval_id] = task
        task.add_done_callback(lambda _, done=approval_id: _resuming.pop(done, None))
        started.append(task)
    return started
