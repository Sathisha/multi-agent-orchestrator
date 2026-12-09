"""Viewing and clearing an agent's memories: service and response model."""

import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from shared.api import api_router
from shared.api.agent import AgentMemoryResponse
from shared.models.agent import AgentMemory
from shared.services.agent import AgentMemoryService


def _memory(**kw):
    return AgentMemory(
        id=uuid.uuid4(),
        agent_id=uuid.uuid4(),
        memory_type="conversation",
        content="User likes tea",
        memory_metadata={"source": "chat"},
        importance_score=0.4,
        access_count=0,
        created_at=datetime.now(timezone.utc),
        **kw,
    )


def test_response_reads_memory_metadata():
    body = AgentMemoryResponse.model_validate(_memory()).model_dump()
    assert body["metadata"] == {"source": "chat"}
    assert body["content"] == "User likes tea"


def _session(found=True, rowcount=3):
    session = MagicMock()
    lookup = MagicMock()
    lookup.first.return_value = ("id",) if found else None
    deleted = MagicMock(rowcount=rowcount)
    session.execute = AsyncMock(side_effect=[lookup, deleted] if found else [lookup])
    session.commit = AsyncMock()
    return session


async def test_clear_deletes_vectors_then_rows():
    session = MagicMock()
    session.execute = AsyncMock(return_value=MagicMock(rowcount=3))
    session.commit = AsyncMock()
    store = MagicMock()

    deleted = await AgentMemoryService(session, store).clear_agent_memories("a1")

    assert deleted == 3
    store.delete_agent_vectors.assert_called_once_with("a1")
    session.commit.assert_awaited_once()


async def test_clear_leaves_rows_when_vector_store_fails():
    session = MagicMock()
    session.execute = AsyncMock()
    session.commit = AsyncMock()
    store = MagicMock()
    store.delete_agent_vectors.side_effect = RuntimeError("chroma down")

    with pytest.raises(RuntimeError):
        await AgentMemoryService(session, store).clear_agent_memories("a1")

    session.execute.assert_not_awaited()
    session.commit.assert_not_awaited()


async def test_delete_one_memory():
    session = _session(found=True)
    store = MagicMock()

    assert await AgentMemoryService(session, store).delete_memory("a1", "m1") is True

    store.delete_agent_vectors.assert_called_once_with("a1", ["m1"])
    assert session.execute.await_count == 2
    session.commit.assert_awaited_once()


async def test_delete_unknown_memory_touches_nothing():
    session = _session(found=False)
    store = MagicMock()

    assert await AgentMemoryService(session, store).delete_memory("a1", "nope") is False

    store.delete_agent_vectors.assert_not_called()
    session.commit.assert_not_awaited()


def test_memory_routes_are_on_the_agents_router():
    from fastapi import FastAPI

    app = FastAPI()
    app.include_router(api_router)
    paths = app.openapi()["paths"]
    assert {"get", "delete"} <= set(paths["/agents/{agent_id}/memories"])
    assert "delete" in paths["/agents/{agent_id}/memories/{memory_id}"]
    assert not any(p.startswith("/memory/") for p in paths)


@pytest.mark.parametrize(
    "config, expected",
    [
        ({}, True),
        (None, True),
        ({"capabilities": {"context_memory_enabled": False}}, False),
        ({"capabilities": {"context_memory_enabled": True}}, True),
        ({"memory_enabled": False, "capabilities": {"context_memory_enabled": True}}, False),
        ({"memory_enabled": True, "capabilities": {"context_memory_enabled": False}}, True),
    ],
)
def test_memory_switch_on_agent_page_is_honoured(config, expected):
    from shared.services.agent_executor import memory_enabled_for

    assert memory_enabled_for(config) is expected
