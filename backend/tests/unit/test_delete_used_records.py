"""Deleting workflows that have run and agents that are in use, and restoring them."""

import uuid
from ipaddress import IPv4Address
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import event, func, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from main import app
from shared.api.auth import get_current_user, get_current_user_or_api_key
from shared.api.dependencies import require_authentication
from shared.database.connection import Base, get_async_db
from shared.models.agent import Agent, AgentExecution, AgentMemory, AgentStatus
from shared.models.chain import (
    Chain, ChainExecution, ChainExecutionLog, ChainExecutionStatus, ChainNode, ChainStatus,
)
from shared.models.chat import ChatMessage, ChatSession
from shared.models.rag import AgentRAGSource, RAGSource
from shared.models.resource_roles import AgentRole
from shared.models.rbac import Role
from shared.models.user import User
from shared.services.agent_executor import AgentExecutorService
from shared.services.auth import get_current_user as get_current_user_service
from shared.services.chain_orchestrator import ChainOrchestratorService, ChainValidationError
from shared.services.rag_service import RAGService
from shared.services.rbac import RBACService

API = "/api/v1"


@pytest.fixture
async def env(tmp_path):
    """The API on a database that enforces foreign keys, as Postgres does."""
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path}/test.db", poolclass=NullPool)

    @event.listens_for(engine.sync_engine, "connect")
    def enforce_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    user = User(id=uuid.uuid4(), email="admin@example.com", username="admin", password_hash="x",
                is_active=True, is_superuser=True)

    async def database():
        async with AsyncSession(engine, expire_on_commit=False) as session:
            yield session

    for dependency in (get_current_user, get_current_user_service, get_current_user_or_api_key,
                       require_authentication):
        app.dependency_overrides[dependency] = lambda: user
    app.dependency_overrides[get_async_db] = database

    async with AsyncSession(engine, expire_on_commit=False) as session:
        session.add(User(id=user.id, email=user.email, username=user.username, password_hash="x"))
        await session.commit()
        # An address of its own, so that tests don't share the app's rate limit.
        address = str(IPv4Address(0x0A000000 + user.id.int % 0xFFFFFF))
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, client=(address, 1)), base_url="http://testserver"
        ) as client:
            yield SimpleNamespace(session=session, client=client, user=user)

    app.dependency_overrides.clear()
    await engine.dispose()


async def _add(session, *records):
    for record in records:
        session.add(record)
        await session.flush()
    await session.commit()
    return records[0]


async def _agent(session, name="Writer"):
    return await _add(session, Agent(id=uuid.uuid4(), name=name, type="conversational",
                                     status=AgentStatus.ACTIVE, config={}))


async def _workflow(session, agent=None, name="Report", run_status=None):
    chain = await _add(session, Chain(id=uuid.uuid4(), name=name, status=ChainStatus.ACTIVE))
    if agent:
        await _add(session, ChainNode(chain_id=chain.id, node_id="write", node_type="agent",
                                      agent_id=agent.id, label="Write"))
    run = None
    if run_status:
        run = await _add(session, ChainExecution(id=uuid.uuid4(), chain_id=chain.id, status=run_status,
                                                 node_results={}, output_data={"write": "done"}))
        await _add(session, ChainExecutionLog(execution_id=run.id, event_type="done", message="Finished"))
    return chain, run


async def test_deleting_a_workflow_that_has_run_keeps_its_runs(env):
    chain, run = await _workflow(env.session, await _agent(env.session), run_status="completed")

    assert (await env.client.delete(f"{API}/chains/{chain.id}")).status_code == 204

    assert (await env.client.get(f"{API}/chains")).json() == []
    assert (await env.client.get(f"{API}/chains/{chain.id}")).status_code == 404
    assert (await env.client.put(f"{API}/chains/{chain.id}", json={"name": "x"})).status_code == 404
    assert (await env.client.delete(f"{API}/chains/{chain.id}")).status_code == 404

    runs = (await env.client.get(f"{API}/chains/{chain.id}/executions")).json()
    assert [r["id"] for r in runs] == [str(run.id)]
    simple = await env.client.get(f"{API}/chains/executions/{run.id}", params={"view": "simple"})
    assert simple.json() == {"Write": "done"}
    assert len((await env.client.get(f"{API}/chains/executions/{run.id}/logs")).json()) == 1


async def test_a_deleted_workflow_cannot_be_run(env):
    chain, _ = await _workflow(env.session, await _agent(env.session))
    await env.client.delete(f"{API}/chains/{chain.id}")

    run = await env.client.post(f"{API}/chains/{chain.id}/execute", json={"input_data": {}})
    assert run.status_code == 400
    assert "not found" in run.json()["detail"]
    with pytest.raises(ChainValidationError):
        await ChainOrchestratorService().create_execution(env.session, chain.id, {})


@pytest.mark.parametrize("status", ["pending", "running", "paused", "awaiting_approval"])
async def test_a_workflow_with_a_run_in_progress_is_not_deleted(env, status):
    chain, run = await _workflow(env.session, run_status=status)

    response = await env.client.delete(f"{API}/chains/{chain.id}")

    assert response.status_code == 409
    assert "1 run in progress" in response.json()["detail"]
    assert (await env.client.get(f"{API}/chains/{chain.id}")).status_code == 200

    run.status = ChainExecutionStatus.CANCELLED
    await env.session.commit()
    assert (await env.client.delete(f"{API}/chains/{chain.id}")).status_code == 204


async def test_chats_of_a_deleted_workflow_stay_readable_but_take_no_messages(env):
    chain, run = await _workflow(env.session, run_status="completed")
    chat = await _add(env.session, ChatSession(id=uuid.uuid4(), user_id=env.user.id, chain_id=chain.id, title="Chat"))
    await _add(env.session, ChatMessage(session_id=chat.id, role="assistant", content="Hi", execution_id=run.id))

    assert (await env.client.delete(f"{API}/chains/{chain.id}")).status_code == 204

    body = (await env.client.get(f"{API}/chat/sessions/{chat.id}")).json()
    assert [m["content"] for m in body["messages"]] == ["Hi"]
    sent = await env.client.post(f"{API}/chat/sessions/{chat.id}/messages", json={"role": "user", "content": "Again"})
    assert sent.status_code == 409
    assert "deleted" in sent.json()["detail"]
    assert await env.session.scalar(select(func.count(ChatMessage.id))) == 1
    new = await env.client.post(f"{API}/chat/sessions", json={"chain_id": str(chain.id)})
    assert new.status_code == 404


async def test_an_agent_used_by_workflows_is_not_deleted_and_the_error_names_them(env):
    agent = await _agent(env.session)
    first, _ = await _workflow(env.session, agent, name="Weekly report", run_status="completed")
    second, _ = await _workflow(env.session, agent, name="Newsletter")

    response = await env.client.delete(f"{API}/agents/{agent.id}")

    assert response.status_code == 409
    assert '"Newsletter", "Weekly report"' in response.json()["detail"]
    assert (await env.client.get(f"{API}/agents/{agent.id}")).status_code == 200

    # Once no workflow uses it any more, it can go.
    for chain in (first, second):
        assert (await env.client.delete(f"{API}/chains/{chain.id}")).status_code == 204
    assert (await env.client.delete(f"{API}/agents/{agent.id}")).status_code == 200


async def test_the_error_shortens_a_long_list_of_workflows(env):
    agent = await _agent(env.session)
    for n in range(7):
        await _workflow(env.session, agent, name=f"W{n}")

    detail = (await env.client.delete(f"{API}/agents/{agent.id}")).json()["detail"]

    assert "7 workflows" in detail
    assert '"W4" and 2 more' in detail
    assert "W5" not in detail


async def test_deleting_an_agent_that_has_run_keeps_its_runs_and_memories(env):
    agent = await _agent(env.session)
    run = await _add(env.session, AgentExecution(id=uuid.uuid4(), agent_id=agent.id, status="completed"))
    await _add(env.session, AgentMemory(agent_id=agent.id, content="Likes tea"))

    assert (await env.client.delete(f"{API}/agents/{agent.id}")).status_code == 200

    assert (await env.client.get(f"{API}/agents")).json() == []
    assert (await env.client.get(f"{API}/agents/{agent.id}")).status_code == 404
    assert (await env.client.delete(f"{API}/agents/{agent.id}")).status_code == 404
    runs = (await env.client.get(f"{API}/agents/{agent.id}/executions")).json()
    assert [r["id"] for r in runs] == [str(run.id)]
    assert await env.session.scalar(select(func.count(AgentMemory.id))) == 1


async def test_a_deleted_agent_cannot_be_run_or_added_to_a_workflow(env):
    agent = await _agent(env.session)
    chain, _ = await _workflow(env.session)
    await env.client.delete(f"{API}/agents/{agent.id}")
    await env.session.refresh(agent)

    with pytest.raises(ValueError, match="not found"):
        await AgentExecutorService(env.session).start_agent_execution(str(agent.id), {})

    nodes = [{"node_id": "write", "node_type": "agent", "agent_id": str(agent.id), "label": "Write"}]
    created = await env.client.post(f"{API}/chains", json={"name": "New", "nodes": nodes, "edges": []})
    assert created.status_code == 400
    assert str(agent.id) in created.json()["detail"]
    updated = await env.client.put(f"{API}/chains/{chain.id}", json={"nodes": nodes, "edges": []})
    assert updated.status_code == 400
    assert await env.session.scalar(select(func.count(Chain.id))) == 1


async def test_the_name_of_a_deleted_agent_can_be_used_again(env):
    agent = await _agent(env.session, name="Writer")
    body = {"name": "Writer", "type": "conversational", "config": {}}
    assert (await env.client.post(f"{API}/agents", json=body)).status_code == 400

    await env.client.delete(f"{API}/agents/{agent.id}")

    assert (await env.client.post(f"{API}/agents", json=body)).status_code == 201


async def test_a_knowledge_source_in_use_is_kept_with_its_search_data(env):
    from unittest.mock import MagicMock

    from shared.api.rag import get_rag_service
    from shared.services.rag_service import RAGService

    agent = await _agent(env.session)
    source = await _add(env.session, RAGSource(id=uuid.uuid4(), name="Docs", content_source="x", owner_id=env.user.id))
    link = await _add(env.session, AgentRAGSource(agent_id=agent.id, rag_source_id=source.id))
    chroma = MagicMock()
    app.dependency_overrides[get_rag_service] = lambda: RAGService(
        env.session, SimpleNamespace(_chroma_client=chroma)
    )

    refused = await env.client.delete(f"{API}/rag/sources/{source.id}")

    assert refused.status_code == 409
    assert '1 agent: "Writer"' in refused.json()["detail"]
    chroma.get_collection.return_value.delete.assert_not_called()

    await env.session.delete(link)
    await env.session.commit()
    assert (await env.client.delete(f"{API}/rag/sources/{source.id}")).status_code == 204
    chroma.get_collection.return_value.delete.assert_called_once()
    assert await env.session.scalar(select(func.count(RAGSource.id))) == 0
async def _delete(env, kind, record):
    assert (await env.client.delete(f"{API}/{kind}/{record.id}")).status_code in (200, 204)


async def _source(env, agent):
    source = await _add(env.session, RAGSource(id=uuid.uuid4(), name="Docs", content_source="x",
                                               owner_id=env.user.id))
    await _add(env.session, AgentRAGSource(agent_id=agent.id, rag_source_id=source.id))
    return source


async def test_a_restored_workflow_is_as_it_was(env):
    chain, run = await _workflow(env.session, await _agent(env.session), run_status="completed")
    before = (await env.client.get(f"{API}/chains/{chain.id}")).json()
    assert (await env.client.post(f"{API}/chains/{chain.id}/restore")).status_code == 404
    await _delete(env, "chains", chain)

    listed = (await env.client.get(f"{API}/chains/deleted")).json()
    assert [(c["id"], c["name"], c["deleted_agents"]) for c in listed] == [(str(chain.id), "Report", [])]
    assert listed[0]["deleted_at"]
    restored = await env.client.post(f"{API}/chains/{chain.id}/restore")

    assert restored.status_code == 200
    assert restored.json() == {"id": str(chain.id), "name": "Report", "restored_agents": []}
    after = (await env.client.get(f"{API}/chains/{chain.id}")).json()
    assert {**after, "updated_at": None} == {**before, "updated_at": None}
    assert (await env.client.get(f"{API}/chains/deleted")).json() == []
    assert (await env.client.get(f"{API}/chains/deleted/{chain.id}")).status_code == 404
    runs = (await env.client.get(f"{API}/chains/{chain.id}/executions")).json()
    assert [r["id"] for r in runs] == [str(run.id)]


async def test_a_deleted_workflow_shows_the_steps_of_its_runs(env):
    chain, _ = await _workflow(env.session, await _agent(env.session), run_status="completed")
    assert (await env.client.get(f"{API}/chains/deleted/{chain.id}")).status_code == 404
    await _delete(env, "chains", chain)

    body = (await env.client.get(f"{API}/chains/deleted/{chain.id}")).json()

    assert body["name"] == "Report"
    assert [(n["node_id"], n["label"]) for n in body["nodes"]] == [("write", "Write")]


async def test_a_workflow_is_not_restored_without_its_deleted_agents(env):
    writer, editor = await _agent(env.session, "Writer"), await _agent(env.session, "Editor")
    chain, _ = await _workflow(env.session, writer)
    # Two steps with one agent: it is named and restored once.
    for node_id, agent in (("again", writer), ("edit", editor)):
        await _add(env.session, ChainNode(chain_id=chain.id, node_id=node_id, node_type="agent",
                                          agent_id=agent.id, label=node_id))
    for kind, record in (("chains", chain), ("agents", writer), ("agents", editor)):
        await _delete(env, kind, record)

    [listed] = (await env.client.get(f"{API}/chains/deleted")).json()
    assert [a["name"] for a in listed["deleted_agents"]] == ["Editor", "Writer"]
    refused = await env.client.post(f"{API}/chains/{chain.id}/restore")

    assert refused.status_code == 409
    assert '2 deleted agents: "Editor", "Writer"' in refused.json()["detail"]
    assert (await env.client.get(f"{API}/chains/{chain.id}")).status_code == 404

    restored = await env.client.post(f"{API}/chains/{chain.id}/restore", json={"restore_agents": True})
    assert restored.status_code == 200
    assert {a["name"] for a in restored.json()["restored_agents"]} == {"Editor", "Writer"}
    assert len((await env.client.get(f"{API}/agents")).json()) == 2
    # The restored workflow uses the agent again.
    assert (await env.client.delete(f"{API}/agents/{writer.id}")).status_code == 409


async def test_a_workflow_can_be_restored_after_its_agent(env):
    agent = await _agent(env.session)
    chain, _ = await _workflow(env.session, agent)
    await _delete(env, "chains", chain)
    await _delete(env, "agents", agent)

    assert (await env.client.post(f"{API}/agents/{agent.id}/restore")).status_code == 200
    assert (await env.client.post(f"{API}/chains/{chain.id}/restore")).status_code == 200


async def test_a_restored_agent_keeps_its_roles_and_knowledge_sources(env):
    agent = await _agent(env.session)
    source = await _source(env, agent)
    role = await _add(env.session, Role(id=uuid.uuid4(), name="writers"))
    await _add(env.session, AgentRole(id=uuid.uuid4(), agent_id=agent.id, role_id=role.id, access_type="view"))
    assert (await env.client.post(f"{API}/agents/{agent.id}/restore")).status_code == 404
    await _delete(env, "agents", agent)
    assert [a["name"] for a in (await env.client.get(f"{API}/agents/deleted")).json()] == ["Writer"]

    restored = await env.client.post(f"{API}/agents/{agent.id}/restore")

    assert restored.json() == {"id": str(agent.id), "name": "Writer", "renamed_from": None}
    assert (await env.client.get(f"{API}/agents/{agent.id}")).json()["status"] == "active"
    assert (await env.client.get(f"{API}/agents/deleted")).json() == []
    # Without a link the agent would search all of the user's sources.
    assert list(await env.session.scalars(select(AgentRAGSource.rag_source_id))) == [source.id]
    roles = (await env.client.get(f"{API}/agents/{agent.id}/roles")).json()
    assert [(r["role_name"], r["access_type"]) for r in roles] == [("writers", "view")]


async def test_a_deleted_agent_does_not_keep_a_knowledge_source_from_being_deleted(env):
    agent = await _agent(env.session)
    source = await _source(env, agent)
    await _delete(env, "agents", agent)

    service = RAGService(env.session, SimpleNamespace(_chroma_client=SimpleNamespace()))
    assert await service.delete_source(source.id, env.user.id)

    assert await env.session.scalar(select(func.count(RAGSource.id))) == 0
    assert (await env.client.post(f"{API}/agents/{agent.id}/restore")).status_code == 200


async def test_restored_agents_whose_name_was_taken_get_another(env):
    old = [await _agent(env.session, "Writer")]
    await _delete(env, "agents", old[0])
    old.append(await _agent(env.session, "Writer"))
    chain, _ = await _workflow(env.session, old[0])
    await _add(env.session, ChainNode(chain_id=chain.id, node_id="b", node_type="agent",
                                      agent_id=old[1].id, label="B"))
    await _delete(env, "chains", chain)
    await _delete(env, "agents", old[1])
    await _agent(env.session, "Writer")

    restored = await env.client.post(f"{API}/chains/{chain.id}/restore", json={"restore_agents": True})

    agents = restored.json()["restored_agents"]
    assert {a["name"] for a in agents} == {"Writer (restored)", "Writer (restored 2)"}
    assert {a["renamed_from"] for a in agents} == {"Writer"}


async def test_a_new_name_fits_the_column(env):
    agent = await _agent(env.session, "x" * 255)
    await _delete(env, "agents", agent)
    await _agent(env.session, "x" * 255)

    name = (await env.client.post(f"{API}/agents/{agent.id}/restore")).json()["name"]

    assert len(name) == 255
    assert name.endswith("x (restored)")


@pytest.mark.parametrize("held, listed, alone, with_agents", [
    ({"workflow.view", "agent.view"}, 200, 403, 403),
    ({"workflow.view", "workflow.manage"}, 200, 409, 403),
    ({"workflow.view", "workflow.manage", "agent.manage"}, 200, 409, 200),
    (set(), 403, 403, 403),
])
async def test_restoring_needs_the_permissions_that_deleting_needs(env, monkeypatch, held, listed, alone, with_agents):
    agent = await _agent(env.session)
    chain, _ = await _workflow(env.session, agent)
    await _delete(env, "chains", chain)
    await _delete(env, "agents", agent)
    env.user.is_superuser = False

    async def user_has_permission(self, user_id, name):
        return name in held
    monkeypatch.setattr(RBACService, "user_has_permission", user_has_permission)

    url = f"{API}/chains/{chain.id}/restore"
    assert (await env.client.get(f"{API}/chains/deleted")).status_code == listed
    assert (await env.client.get(f"{API}/chains/deleted/{chain.id}")).status_code == listed
    assert (await env.client.get(f"{API}/agents/deleted")).status_code == (200 if "agent.view" in held else 403)
    if "agent.manage" not in held:
        assert (await env.client.post(f"{API}/agents/{agent.id}/restore")).status_code == 403
    assert (await env.client.post(url)).status_code == alone
    assert (await env.client.post(url, json={"restore_agents": True})).status_code == with_agents
