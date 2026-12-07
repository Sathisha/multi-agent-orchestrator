"""Agent memory collections: per-agent names, and migration from the old tenant-scoped names."""

import chromadb
import pytest

from shared.services.memory_manager import MemoryManager


@pytest.fixture
def manager(tmp_path):
    mm = MemoryManager()
    mm._chroma_client = chromadb.PersistentClient(path=str(tmp_path))
    return mm


def _seed(client, name, doc_id, text):
    col = client.create_collection(name)
    col.add(ids=[doc_id], documents=[text], embeddings=[[0.1, 0.2, 0.3]])
    return col


def _names(client):
    return sorted(c if isinstance(c, str) else c.name for c in client.list_collections())


async def test_new_agent_gets_agent_collection(manager):
    col = await manager._get_or_create_collection("a1")
    assert col.name == "agent_a1"
    assert _names(manager._chroma_client) == ["agent_a1"]


async def test_legacy_tenant_collection_is_renamed_and_kept(manager):
    _seed(manager._chroma_client, "tenant_default_agent_a1", "m1", "likes tea")

    col = await manager._get_or_create_collection("a1")

    assert col.name == "agent_a1"
    assert _names(manager._chroma_client) == ["agent_a1"]
    assert col.get(ids=["m1"])["documents"] == ["likes tea"]


async def test_prefers_default_tenant_and_leaves_others(manager):
    _seed(manager._chroma_client, "tenant_acme_agent_a1", "x", "other tenant")
    _seed(manager._chroma_client, "tenant_default_agent_a1", "m1", "likes tea")

    col = await manager._get_or_create_collection("a1")

    assert col.get(ids=["m1"])["documents"] == ["likes tea"]
    assert _names(manager._chroma_client) == ["agent_a1", "tenant_acme_agent_a1"]


async def test_other_agents_untouched(manager):
    _seed(manager._chroma_client, "tenant_default_agent_a10", "m", "a10's memory")

    await manager._get_or_create_collection("a1")

    assert _names(manager._chroma_client) == ["agent_a1", "tenant_default_agent_a10"]


async def test_existing_agent_collection_wins(manager):
    _seed(manager._chroma_client, "agent_a1", "new", "current")
    _seed(manager._chroma_client, "tenant_default_agent_a1", "old", "legacy")

    col = await manager._get_or_create_collection("a1")

    assert col.get(ids=["new"])["documents"] == ["current"]
    assert "tenant_default_agent_a1" in _names(manager._chroma_client)
