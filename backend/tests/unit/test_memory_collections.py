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


def test_delete_agent_vectors_drops_current_and_legacy_collections(manager):
    _seed(manager._chroma_client, "agent_a1", "m1", "current")
    _seed(manager._chroma_client, "tenant_default_agent_a1", "m0", "legacy")
    _seed(manager._chroma_client, "agent_a10", "m2", "other agent")

    manager.delete_agent_vectors("a1")

    assert _names(manager._chroma_client) == ["agent_a10"]


def test_delete_agent_vectors_by_id_keeps_the_rest(manager):
    col = _seed(manager._chroma_client, "agent_a1", "m1", "forget me")
    col.add(ids=["m2"], documents=["keep me"], embeddings=[[0.3, 0.2, 0.1]])

    manager.delete_agent_vectors("a1", ["m1"])

    assert col.get()["ids"] == ["m2"]


def test_delete_agent_vectors_without_collection_is_a_no_op(manager):
    manager.delete_agent_vectors("nobody")
    manager.delete_agent_vectors("nobody", ["x"])
    assert _names(manager._chroma_client) == []


def test_migrate_legacy_collections(manager):
    client = manager._chroma_client
    _seed(client, "tenant_default_agent_a1", "m1", "a1 memory")
    _seed(client, "tenant_acme_agent_a1", "x", "other tenant")
    _seed(client, "tenant_default_agent_a2", "m2", "a2 memory")
    _seed(client, "agent_a3", "new", "current")
    _seed(client, "tenant_default_agent_a3", "old", "legacy")
    _seed(client, "rag_kb_owner", "d", "unrelated")

    dry = manager.migrate_legacy_collections(dry_run=True)
    assert "agent_a1" not in _names(client)

    report = manager.migrate_legacy_collections()

    assert report == dry
    assert sorted(report["renamed"]) == [
        ["tenant_default_agent_a1", "agent_a1"],
        ["tenant_default_agent_a2", "agent_a2"],
    ]
    assert sorted(report["skipped"]) == ["tenant_acme_agent_a1", "tenant_default_agent_a3"]
    assert _names(client) == [
        "agent_a1", "agent_a2", "agent_a3", "rag_kb_owner",
        "tenant_acme_agent_a1", "tenant_default_agent_a3",
    ]
    assert client.get_collection("agent_a2").get(ids=["m2"])["documents"] == ["a2 memory"]
    assert manager.migrate_legacy_collections()["renamed"] == []
