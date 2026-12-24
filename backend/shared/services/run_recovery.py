"""Durable runs: carry on an agent or workflow run whose backend went away.

While a run is in progress it has a ``run_checkpoints`` row, which is both

- a **lease**: a token for whoever runs it and a heartbeat. The lifecycle
  monitor renews the heartbeat of every run in this process; a run whose
  heartbeat is older than ``LEASE_SECONDS`` (crash), or whose lease was given
  back (clean shutdown), is claimed and resumed by any backend process.
- a **checkpoint**: how far it got. The agent executor saves the tool loop
  around every tool call. Completed workflow steps are in the
  chain_executions row; agent steps keep their own checkpoint row.

Two rules keep a resumed run from doing things twice:

- Every write goes through ``fence``, which fails with RunLeaseLost once
  someone else holds the lease (or the run was cancelled), so a process that
  only seemed dead stops before its next tool call.
- A tool call that was running when the backend went away is never repeated
  automatically: it may have taken effect. The model is told so instead
  (INTERRUPTED_CALL in agent_runtime.py).

Model calls have no such effect, so an unfinished one is simply made again.
Agent runs made for a waiting caller (an MCP tool call, an evaluation) are not
leased: nobody could receive the answer after a restart.
"""

import asyncio
import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set

from sqlalchemy import delete, insert, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..config.settings import get_settings
from ..models.run_checkpoint import RunCheckpoint

logger = logging.getLogger(__name__)

HEARTBEAT_SECONDS = 15
LEASE_SECONDS = 60
# Runs resumed at the same time per process, so a restart with many
# interrupted runs doesn't start them all at once.
MAX_CONCURRENT_RECOVERIES = 5

KIND_AGENT = "agent"
KIND_CHAIN = "chain"


class RunLeaseLost(Exception):
    """This run was cancelled, ended, or is now run by another process. Stop without writing."""

    def __init__(self, message: str = "", run_id: Optional[uuid.UUID] = None):
        super().__init__(message)
        self.run_id = run_id


@dataclass(eq=False)
class Lease:
    run_id: uuid.UUID
    token: str = field(default_factory=lambda: str(uuid.uuid4()))
    # The task doing the work, cancelled on shutdown.
    task: Optional[asyncio.Task] = None
    # The row's state as this process knows it (workflow runs only).
    state: Dict[str, Any] = field(default_factory=dict)


# Leases this process keeps alive.
_held: Dict[uuid.UUID, Lease] = {}
_recovering: Set[asyncio.Task] = set()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _uuid(value: Any) -> uuid.UUID:
    return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))


def drop_nul(value: Any) -> Any:
    """Drop NUL characters, which tool output may contain and JSONB rejects."""
    if isinstance(value, str):
        return value.replace("\x00", "")
    if isinstance(value, dict):
        return {drop_nul(k): drop_nul(v) for k, v in value.items()}
    if isinstance(value, list):
        return [drop_nul(v) for v in value]
    return value


# --- Leases -----------------------------------------------------------------


async def begin(session: AsyncSession, run_id: Any, kind: str, state: Optional[Dict[str, Any]] = None) -> Lease:
    """Lease a run that starts now. Takes effect with the caller's commit."""
    lease = Lease(_uuid(run_id), state=dict(state or {}))
    await session.execute(insert(RunCheckpoint).values(
        run_id=lease.run_id, kind=kind, state=drop_nul(state or {}),
        lease_token=lease.token, heartbeat_at=_now(), attempts=0, created_at=_now(),
    ))
    _held[lease.run_id] = lease
    return lease


def held(run_id: Any) -> Optional[Lease]:
    """This process's lease on a run, if it has one."""
    try:
        return _held.get(_uuid(run_id))
    except ValueError:
        return None


def drop(lease: Optional[Lease]) -> None:
    """Stop renewing a lease. If the run didn't end, it is picked up once the lease expires."""
    if lease is not None and _held.get(lease.run_id) is lease:
        del _held[lease.run_id]


async def fence(session: AsyncSession, lease: Optional[Lease]) -> None:
    """Fail unless ``lease`` still holds the run. Part of the caller's transaction,
    so nobody can claim the run between this check and the commit."""
    if lease is None:
        return
    renewed = await session.execute(
        update(RunCheckpoint)
        .where(RunCheckpoint.run_id == lease.run_id, RunCheckpoint.lease_token == lease.token)
        .values(heartbeat_at=_now())
        .execution_options(synchronize_session=False)
    )
    if renewed.rowcount != 1:
        await session.rollback()
        raise RunLeaseLost(f"Run {lease.run_id} was stopped or is continued elsewhere", lease.run_id)


async def forget(session: AsyncSession, run_id: Any) -> None:
    """Delete a run's checkpoints, whoever holds it. Commits with the caller."""
    run_id = _uuid(run_id)
    await session.execute(
        delete(RunCheckpoint)
        .where(or_(RunCheckpoint.run_id == run_id, RunCheckpoint.chain_execution_id == run_id))
        .execution_options(synchronize_session=False)
    )


async def finish(session: AsyncSession, lease: Optional[Lease]) -> None:
    """The run ended or paused: remove its checkpoints together with the
    caller's final update. Raises RunLeaseLost if it isn't ours any more."""
    if lease is None:
        return
    await fence(session, lease)
    await forget(session, lease.run_id)


async def heartbeat(session_factory=None) -> None:
    tokens = [lease.token for lease in _held.values()]
    if not tokens:
        return
    async with (session_factory or _session_factory())() as session:
        await session.execute(
            update(RunCheckpoint).where(RunCheckpoint.lease_token.in_(tokens)).values(heartbeat_at=_now())
            .execution_options(synchronize_session=False)
        )
        await session.commit()


async def release_all(session_factory=None, timeout: float = 5.0) -> None:
    """On shutdown: stop the runs in this process and give their leases back,
    so the next process carries on at once instead of waiting for them to expire."""
    leases = list(_held.values())
    if not leases:
        return
    current = asyncio.current_task()
    tasks = {lease.task for lease in leases if lease.task and lease.task is not current and not lease.task.done()}
    for task in tasks:
        task.cancel()
    if tasks:
        await asyncio.wait(tasks, timeout=timeout)
    async with (session_factory or _session_factory())() as session:
        await session.execute(
            update(RunCheckpoint).where(RunCheckpoint.lease_token.in_([lease.token for lease in leases]))
            .values(lease_token=None)
            .execution_options(synchronize_session=False)
        )
        await session.commit()
    for lease in leases:
        drop(lease)
    logger.info(f"Released {len(leases)} unfinished run(s) for the next backend process")


# --- Agent checkpoints --------------------------------------------------------


class AgentCheckpointer:
    """Saves one agent run's progress under its own lease or its workflow's."""

    def __init__(self, lease: Lease, run_id: Any, chain_execution_id: Any = None, chain_node_id: Optional[str] = None,
                 workflow_spend: Any = None):
        self.workflow_spend = workflow_spend
        self.lease = lease
        self.run_id = _uuid(run_id)
        self.chain_execution_id = _uuid(chain_execution_id) if chain_execution_id else None
        self.chain_node_id = chain_node_id
        # The run's last saved state: where a repeated workflow step carries on.
        self.progress: Optional[Dict[str, Any]] = None

    @classmethod
    def for_run(cls, context: Any) -> Optional["AgentCheckpointer"]:
        """The checkpointer of a run, or None if the run isn't durable."""
        lease = held(context.chain_execution_id or context.execution_id)
        if lease is None:
            return None
        return cls(lease, context.execution_id, context.chain_execution_id, context.chain_node_id,
                   context.workflow_spend)

    async def save(self, session: AsyncSession, state: Dict[str, Any]) -> None:
        self.progress = state
        await self._write(session, state)
        await session.commit()

    async def finish(self, session: AsyncSession, result: Any, retry: Optional[Dict[str, Any]] = None) -> None:
        """Record the end (or pause) of the run. Commits with the caller.

        An agent step keeps its result until the workflow has stored it:
        without that, a restart in between would run the step again. ``retry``
        is the state another attempt at a failed step starts from.
        """
        if self.chain_execution_id is None:
            await finish(session, self.lease)
        else:
            await self._write(session, {
                "mode": "done", "result": result.model_dump(mode="json"), **({"retry": retry} if retry else {}),
            })

    async def _write(self, session: AsyncSession, state: Dict[str, Any]) -> None:
        await fence(session, self.lease)
        if self.workflow_spend is not None:
            # The total of all steps, read while fence holds the row's lock, so a
            # parallel step can't put back an older one. See spend_so_far.
            self.lease.state["spend"] = self.workflow_spend.to_dict()
            await session.execute(
                update(RunCheckpoint).where(RunCheckpoint.run_id == self.lease.run_id)
                .values(state=drop_nul(self.lease.state))
                .execution_options(synchronize_session=False)
            )
        written = await session.execute(
            update(RunCheckpoint).where(RunCheckpoint.run_id == self.run_id).values(state=drop_nul(state))
            .execution_options(synchronize_session=False)
        )
        if written.rowcount == 0:
            await session.execute(insert(RunCheckpoint).values(
                run_id=self.run_id, kind=KIND_AGENT, chain_execution_id=self.chain_execution_id,
                chain_node_id=self.chain_node_id, state=drop_nul(state), attempts=0, created_at=_now(),
            ))


def spend_so_far(run_id: Any) -> Optional[Dict[str, Any]]:
    """What an interrupted workflow run had spent at its last step checkpoint
    (WorkflowSpend.to_dict), including steps that hadn't ended."""
    lease = held(run_id)
    return lease.state.get("spend") if lease is not None else None


async def step_checkpoint(session: AsyncSession, chain_execution_id: Any, node_id: str) -> Optional[Dict[str, Any]]:
    """What the agent run of a workflow step had saved, if anything."""
    rows = await session.execute(
        select(RunCheckpoint.state)
        .where(RunCheckpoint.chain_execution_id == _uuid(chain_execution_id), RunCheckpoint.chain_node_id == node_id)
        .order_by(RunCheckpoint.created_at.desc())
    )
    return rows.scalars().first()


# --- Recovery -----------------------------------------------------------------


def _interrupted():
    return or_(
        RunCheckpoint.lease_token.is_(None),
        RunCheckpoint.heartbeat_at < _now() - timedelta(seconds=LEASE_SECONDS),
    )


async def recover_interrupted_runs(session_factory=None) -> List[asyncio.Task]:
    """Claim runs nobody is running and carry them on in the background."""
    session_factory = session_factory or _session_factory()
    room = MAX_CONCURRENT_RECOVERIES - len(_recovering)
    if room <= 0:
        return []
    started = []
    async with session_factory() as session:
        rows = (await session.execute(
            select(RunCheckpoint.run_id, RunCheckpoint.kind)
            .where(RunCheckpoint.chain_execution_id.is_(None))
            .where(_interrupted())
            .order_by(RunCheckpoint.created_at)
            .limit(room)
        )).all()
        for run_id, kind in rows:
            lease = Lease(_uuid(run_id))
            # Conditional, so only one of several backend processes gets it.
            claimed = await session.execute(
                update(RunCheckpoint)
                .where(RunCheckpoint.run_id == run_id)
                .where(_interrupted())
                .values(lease_token=lease.token, heartbeat_at=_now(), attempts=RunCheckpoint.attempts + 1)
                .execution_options(synchronize_session=False)
            )
            await session.commit()
            if claimed.rowcount != 1:
                continue
            _held[lease.run_id] = lease
            lease.task = asyncio.create_task(_carry_on(lease, kind, session_factory))
            _recovering.add(lease.task)
            lease.task.add_done_callback(_recovering.discard)
            started.append(lease.task)
    return started


async def _carry_on(lease: Lease, kind: str, session_factory) -> None:
    try:
        async with session_factory() as session:
            row = await session.get(RunCheckpoint, lease.run_id)
            if row is None:
                return
            state, attempts, created_at = row.state or {}, row.attempts, row.created_at
            lease.state = dict(state)
            execution = await _execution(session, kind, lease.run_id)
            status = str(getattr(execution.status, "value", execution.status)) if execution else None
            if status not in ("pending", "running"):
                # Cancelled or finished; only the checkpoint was left behind.
                await forget(session, lease.run_id)
                await session.commit()
                return
            reason = _give_up_reason(attempts, created_at)
            if reason:
                logger.warning(f"Not resuming interrupted {kind} run {lease.run_id}: {reason}")
                execution.status = "failed"
                execution.error_message = reason
                execution.completed_at = _now()
                await finish(session, lease)
                if kind == KIND_CHAIN:
                    from .tool_approval import ToolApprovalService
                    await ToolApprovalService(session).close_requests(
                        "The workflow run ended", chain_execution_id=lease.run_id
                    )
                await session.commit()
                if kind == KIND_CHAIN:
                    from .chat_response import post_chat_followup
                    await post_chat_followup(session, execution, state.get("chat_session_id"))
                return

            logger.info(f"Resuming interrupted {kind} run {lease.run_id} (attempt {attempts})")
            if kind == KIND_AGENT:
                from .agent_executor import AgentExecutorService
                await AgentExecutorService(session).resume_interrupted(state)
                return

        from .chain_orchestrator import ChainOrchestratorService
        await ChainOrchestratorService(session_maker=session_factory).resume_interrupted(
            lease.run_id, chat_session_id=state.get("chat_session_id")
        )
    except RunLeaseLost as e:
        logger.info(str(e))
    except Exception:
        # The lease is dropped below, so it is tried again until attempts run out.
        logger.exception(f"Resuming interrupted {kind} run {lease.run_id} failed")
    finally:
        drop(lease)


async def fail_orphaned_chains(session: AsyncSession, max_age_hours: float = 1) -> int:
    """Fail workflow runs that say "running" but have no checkpoint row, so nothing
    runs or will resume them: they were interrupted before this table existed."""
    from ..models.chain import ChainExecution

    failed = await session.execute(
        update(ChainExecution)
        .where(ChainExecution.status.in_(["pending", "running"]))
        .where(ChainExecution.started_at < _now() - timedelta(hours=max_age_hours))
        .where(ChainExecution.id.not_in(select(RunCheckpoint.run_id)))
        .values(status="failed", completed_at=_now(), error_message="The backend stopped while this run was in progress.")
        .execution_options(synchronize_session=False)
    )
    await session.commit()
    return failed.rowcount


async def _execution(session: AsyncSession, kind: str, run_id: uuid.UUID) -> Any:
    if kind == KIND_CHAIN:
        from ..models.chain import ChainExecution
        return await session.get(ChainExecution, run_id)
    from ..models.agent import AgentExecution
    return await session.get(AgentExecution, run_id)


def _give_up_reason(attempts: int, created_at: datetime) -> Optional[str]:
    limits = get_settings().run_recovery
    if limits.max_attempts == 0:
        return "The backend restarted while this run was in progress, and resuming runs is turned off."
    if attempts > limits.max_attempts:
        return f"The backend stopped during this run {attempts} times, so it was not resumed again."
    created_at = created_at if created_at.tzinfo else created_at.replace(tzinfo=timezone.utc)
    if limits.max_age_hours and created_at < _now() - timedelta(hours=limits.max_age_hours):
        return f"The backend restarted while this run was in progress, more than {limits.max_age_hours:g} hours after it started."
    return None


def _session_factory():
    from ..database.connection import AsyncSessionLocal
    return AsyncSessionLocal
