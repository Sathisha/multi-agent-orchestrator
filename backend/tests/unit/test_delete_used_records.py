"""Deleting workflows that have run and agents that are in use."""

import uuid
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
from shared.models.user import User
from shared.services.agent_executor import AgentExecutorService
from shared.services.auth import get_current_user as get_current_user_service
from shared.services.chain_orchestrator import ChainOrchestratorService, ChainValidationError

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
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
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
    source = await _add(env.session, RAGSource(id=uuid.uuid4(), name="Docs", content_source="x", owner_id=env.user.id))
    await _add(env.session, AgentRAGSource(agent_id=agent.id, rag_source_id=source.id))

    assert (await env.client.delete(f"{API}/agents/{agent.id}")).status_code == 200

    assert (await env.client.get(f"{API}/agents")).json() == []
    assert (await env.client.get(f"{API}/agents/{agent.id}")).status_code == 404
    assert (await env.client.delete(f"{API}/agents/{agent.id}")).status_code == 404
    runs = (await env.client.get(f"{API}/agents/{agent.id}/executions")).json()
    assert [r["id"] for r in runs] == [str(run.id)]
    assert await env.session.scalar(select(func.count(AgentMemory.id))) == 1
    # A link from an agent nobody can open would keep the source from being deleted.
    assert await env.session.scalar(select(func.count(AgentRAGSource.id))) == 0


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
