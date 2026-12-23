"""Deleting workflows and agents without losing what they did.

Runs, logs, chats and memories point at the workflow or agent they belong to.
So a delete sets ``is_deleted``: the record disappears from lists and can't be
opened, changed or run, but its history stays readable by id. A delete that
would break something still in use is refused with ``InUseError``.
"""

from typing import Iterable, Set
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.agent import Agent
from ..models.chain import Chain, ChainExecution, ChainExecutionStatus, ChainNode
from ..models.rag import AgentRAGSource
from ..models.resource_roles import AgentRole

MAX_NAMES = 5

FINISHED = (
    ChainExecutionStatus.COMPLETED.value,
    ChainExecutionStatus.FAILED.value,
    ChainExecutionStatus.CANCELLED.value,
    ChainExecutionStatus.BLOCKED.value,
)


class InUseError(Exception):
    """The record is still in use; the message says by what."""


async def delete_workflow(session: AsyncSession, chain_id: UUID) -> bool:
    """Mark a workflow deleted. False if there is no such workflow."""
    chain = (await session.execute(
        select(Chain).where(Chain.id == chain_id, Chain.is_deleted.is_(False)).with_for_update()
    )).scalar_one_or_none()
    if chain is None:
        return False

    active = await session.scalar(
        select(func.count(ChainExecution.id)).where(
            ChainExecution.chain_id == chain_id, ChainExecution.status.not_in(FINISHED)
        )
    )
    if active:
        raise InUseError(
            f'Workflow "{chain.name}" has {active} {"run" if active == 1 else "runs"} in progress. '
            "Cancel or finish them first; a run that waits on the Approvals page ends once it is decided."
        )

    chain.is_deleted = True
    await session.commit()
    return True


async def delete_agent(session: AsyncSession, agent_id: UUID) -> bool:
    """Mark an agent deleted. False if there is no such agent."""
    # The lock makes a workflow that is being saved with this agent wait, or
    # makes this wait for it (see missing_agents).
    agent = (await session.execute(
        select(Agent).where(Agent.id == agent_id, Agent.is_deleted.is_(False)).with_for_update()
    )).scalar_one_or_none()
    if agent is None:
        return False

    names = list((await session.execute(
        select(Chain.name)
        .where(
            Chain.is_deleted.is_(False),
            Chain.id.in_(select(ChainNode.chain_id).where(ChainNode.agent_id == agent_id)),
        )
        .order_by(Chain.name)
    )).scalars())
    if names:
        listed = ", ".join(f'"{name}"' for name in names[:MAX_NAMES])
        if len(names) > MAX_NAMES:
            listed += f" and {len(names) - MAX_NAMES} more"
        count = "1 workflow" if len(names) == 1 else f"{len(names)} workflows"
        raise InUseError(
            f'Agent "{agent.name}" is used by {count}: {listed}. Remove it from them first.'
        )

    # Settings, not history. A source link left behind would block deleting the source.
    await session.execute(delete(AgentRAGSource).where(AgentRAGSource.agent_id == agent_id))
    await session.execute(delete(AgentRole).where(AgentRole.agent_id == agent_id))
    agent.is_deleted = True
    await session.commit()
    return True


async def missing_agents(session: AsyncSession, agent_ids: Iterable[UUID]) -> Set[UUID]:
    """Those of the ids that are no (or a deleted) agent. The rest can't be deleted until commit."""
    wanted = set(agent_ids)
    if not wanted:
        return wanted
    found = await session.execute(
        select(Agent.id)
        .where(Agent.id.in_(wanted), Agent.is_deleted.is_(False))
        .order_by(Agent.id)
        .with_for_update(read=True, key_share=True)
    )
    return wanted - set(found.scalars())
