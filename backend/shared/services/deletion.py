"""Deleting and restoring workflows and agents without losing what they did.

Runs, logs, chats and memories point at the workflow or agent they belong to.
So a delete sets ``is_deleted``: the record disappears from lists and can't be
opened, changed or run, but its history stays readable by id. A delete that
would break something still in use is refused with ``InUseError``.

A restore clears the flag. An agent keeps its role grants and knowledge source
links while it is deleted, because they decide who may use it and what it may
read: an agent without links searches all of the user's sources. A workflow
that is not deleted never uses a deleted agent, so its agents are restored
with it or the restore is refused with ``DeletedAgentsError``.
"""

from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Set, Tuple
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.agent import Agent
from ..models.chain import Chain, ChainExecution, ChainExecutionStatus, ChainNode

MAX_NAMES = 5
MAX_NAME_LENGTH = 255  # agents.name

FINISHED = (
    ChainExecutionStatus.COMPLETED.value,
    ChainExecutionStatus.FAILED.value,
    ChainExecutionStatus.CANCELLED.value,
    ChainExecutionStatus.BLOCKED.value,
)


class InUseError(Exception):
    """The record is still in use; the message says by what."""


class DeletedAgentsError(Exception):
    """The workflow can't be restored alone: agents it uses are deleted too."""


@dataclass
class RestoredAgent:
    agent: Agent
    renamed_from: Optional[str] = None  # its old name, when another agent has that name now


def _listed(names: List[str]) -> str:
    listed = ", ".join(f'"{name}"' for name in names[:MAX_NAMES])
    if len(names) > MAX_NAMES:
        listed += f" and {len(names) - MAX_NAMES} more"
    return listed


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
        count = "1 workflow" if len(names) == 1 else f"{len(names)} workflows"
        raise InUseError(
            f'Agent "{agent.name}" is used by {count}: {_listed(names)}. Remove it from them first.'
        )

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


async def _free_name(session: AsyncSession, name: str) -> str:
    """The name, or a variant of it when another agent took it in the meantime."""
    candidate, n = name, 1
    while await session.scalar(
        select(Agent.id).where(Agent.name == candidate, Agent.is_deleted.is_(False)).limit(1)
    ):
        suffix = " (restored)" if n == 1 else f" (restored {n})"
        candidate = name[:MAX_NAME_LENGTH - len(suffix)] + suffix
        n += 1
    return candidate


async def _undelete_agent(session: AsyncSession, agent: Agent) -> RestoredAgent:
    old_name = agent.name
    agent.name = await _free_name(session, old_name)
    agent.is_deleted = False
    await session.flush()  # the next agent's name check must see this one
    return RestoredAgent(agent, old_name if agent.name != old_name else None)


async def restore_agent(session: AsyncSession, agent_id: UUID) -> Optional[RestoredAgent]:
    """Bring a deleted agent back. None if there is no such deleted agent."""
    agent = (await session.execute(
        select(Agent).where(Agent.id == agent_id, Agent.is_deleted.is_(True)).with_for_update()
    )).scalar_one_or_none()
    if agent is None:
        return None
    restored = await _undelete_agent(session, agent)
    await session.commit()
    return restored


async def restore_workflow(
    session: AsyncSession, chain_id: UUID, with_agents: bool = False
) -> Optional[Tuple[Chain, List[RestoredAgent]]]:
    """Bring a deleted workflow back, and with ``with_agents`` its deleted agents.

    None if there is no such deleted workflow.
    """
    chain = (await session.execute(
        select(Chain).where(Chain.id == chain_id, Chain.is_deleted.is_(True)).with_for_update()
    )).scalar_one_or_none()
    if chain is None:
        return None

    # Locked, so that none of them is deleted before this commits: delete_agent
    # doesn't see this workflow until then.
    agents = (await session.execute(
        select(Agent)
        .where(Agent.id.in_(select(ChainNode.agent_id).where(ChainNode.chain_id == chain_id)))
        .order_by(Agent.id)
        .with_for_update()
    )).scalars().all()
    deleted = [agent for agent in agents if agent.is_deleted]
    if deleted and not with_agents:
        names = sorted(agent.name for agent in deleted)
        which = "a deleted agent" if len(names) == 1 else f"{len(names)} deleted agents"
        raise DeletedAgentsError(
            f'Workflow "{chain.name}" uses {which}: {_listed(names)}. '
            f'Restore {"it" if len(names) == 1 else "them"} too.'
        )

    restored = [await _undelete_agent(session, agent) for agent in deleted]
    chain.is_deleted = False
    await session.commit()
    return chain, restored


async def deleted_agents_of(session: AsyncSession, chain_ids: Iterable[UUID]) -> Dict[UUID, List[Agent]]:
    """The deleted agents that each of the workflows uses, by name."""
    rows = (await session.execute(
        select(ChainNode.chain_id, Agent)
        .join(Agent, Agent.id == ChainNode.agent_id)
        .where(ChainNode.chain_id.in_(list(chain_ids)), Agent.is_deleted.is_(True))
        .order_by(Agent.name, Agent.id)
    )).all()
    found: Dict[UUID, List[Agent]] = {}
    for chain_id, agent in rows:
        agents = found.setdefault(chain_id, [])
        if agent not in agents:
            agents.append(agent)
    return found
