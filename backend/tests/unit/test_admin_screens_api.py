"""The API behind the users, roles, knowledge base and monitoring screens."""

import asyncio
import time
import uuid
from contextlib import asynccontextmanager
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from main import app
from shared.api.auth import get_current_user
from shared.api.dependencies import require_authentication
from shared.api.rag import get_rag_service
from shared.database.connection import Base, get_async_db
from shared.models.agent import Agent, AgentStatus
from shared.models.chain import Chain, ChainStatus
from shared.models.rag import RAGSource, RAGSourceRole, RAGSourceType, RAGStatus
from shared.models.rbac import Role
from shared.models.user import User
from shared.services import monitoring
from shared.services.auth import get_current_user as get_current_user_service
from shared.services.rag_service import RAGService

API = "/api/v1"
NEW_USER = {"email": "bo@example.com", "password": "Passw0rd1", "full_name": "Bo Berg"}


@pytest.fixture
async def env(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path}/test.db", poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    def new_session():
        return AsyncSession(engine, expire_on_commit=False)

    async def database():
        async with new_session() as session:
            yield session

    async with new_session() as session:
        admin = User(id=uuid.uuid4(), email="admin@example.com", username="admin",
                     password_hash="x", is_superuser=True)
        session.add_all([
            admin,
            Role(id=uuid.uuid4(), name="reader", description="Reads"),
            Role(id=uuid.uuid4(), name="standard_user", description="Built in", is_system_role=True),
        ])
        await session.commit()

        acting = SimpleNamespace(user=admin)
        for dependency in (get_current_user, get_current_user_service, require_authentication):
            app.dependency_overrides[dependency] = lambda: acting.user
        app.dependency_overrides[get_async_db] = database
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            yield SimpleNamespace(session=session, new_session=new_session, client=client,
                                  acting=acting, admin=admin)

    app.dependency_overrides.clear()
    await engine.dispose()


async def _role_id(env, name):
    roles = (await env.client.get(f"{API}/auth/roles")).json()
    return next(role["id"] for role in roles if role["name"] == name)


async def _create_user(env, **fields):
    response = await env.client.post(f"{API}/auth/users", json={**NEW_USER, **fields})
    assert response.status_code == 201, response.text
    return response.json()


async def test_creating_a_user_returns_it_with_its_roles(env):
    user = await _create_user(env, role_ids=[await _role_id(env, "reader")])

    assert user["full_name"] == "Bo Berg"
    assert [role["name"] for role in user["roles"]] == ["reader"]


async def test_saving_a_user_returns_it_and_keeps_roles_that_were_not_sent(env):
    user = await _create_user(env, role_ids=[await _role_id(env, "reader")])

    response = await env.client.put(f"{API}/auth/users/{user['id']}", json={"full_name": "Bo Lind"})

    assert response.status_code == 200, response.text
    assert response.json()["full_name"] == "Bo Lind"
    assert [role["name"] for role in response.json()["roles"]] == ["reader"]


async def test_only_an_active_status_lets_a_user_sign_in(env):
    credentials = {"email": NEW_USER["email"], "password": NEW_USER["password"]}

    async def set_status(status):
        response = await env.client.put(f"{API}/auth/users/{user['id']}", json={"status": status})
        assert response.status_code == 200, response.text
        return (await env.client.post(f"{API}/auth/login", json=credentials)).status_code

    user = await _create_user(env, status="suspended")
    assert (await env.client.post(f"{API}/auth/login", json=credentials)).status_code == 401
    assert await set_status("active") == 200
    assert await set_status("suspended") == 401


async def test_admins_cannot_deactivate_themselves(env):
    for change in ({"is_active": False}, {"status": "suspended"}):
        response = await env.client.put(f"{API}/auth/users/{env.admin.id}", json=change)
        assert response.status_code == 400
        assert response.json()["detail"] == "Cannot deactivate your own account"


async def test_an_email_in_use_is_refused(env):
    user = await _create_user(env)
    response = await env.client.put(f"{API}/auth/users/{user['id']}", json={"email": env.admin.email})
    assert response.status_code == 400
    assert "already exists" in response.json()["detail"]


async def test_role_lists_work_with_a_role_made_on_the_screen(env):
    created = await env.client.post(
        f"{API}/auth/roles", json={"name": "reviewer", "description": "d", "permissions": ["agent.view"]}
    )
    assert created.status_code == 201, created.text
    assert [p["name"] for p in created.json()["permissions"]] == ["agent.view"]

    # The list every signed-in user reads (role pickers)
    listed = await env.client.get(f"{API}/auth/roles/")
    assert listed.status_code == 200, listed.text
    assert "reviewer" in [role["name"] for role in listed.json()]

    renamed = await env.client.put(f"{API}/auth/roles/{created.json()['id']}", json={"name": "approver"})
    assert (renamed.json()["name"], renamed.json()["display_name"]) == ("approver", "approver")

    await env.client.delete(f"{API}/auth/roles/{created.json()['id']}")
    assert "approver" not in [r["name"] for r in (await env.client.get(f"{API}/auth/roles/")).json()]


async def test_a_source_shared_with_a_role_is_listed_for_its_members(env):
    app.dependency_overrides[get_rag_service] = lambda: RAGService(env.session, None)
    member = await _create_user(env, role_ids=[await _role_id(env, "reader")])
    source = RAGSource(id=uuid.uuid4(), name="Handbook", source_type=RAGSourceType.PDF, content_source="h.pdf",
                       owner_id=env.admin.id, status=RAGStatus.COMPLETED, is_public=False)
    env.session.add(source)
    await env.session.commit()
    env.acting.user = await env.session.get(User, uuid.UUID(member["id"]))

    sources = f"{API}/rag/sources"
    env.acting.user.is_superuser = True  # only so the route's permission check passes
    assert (await env.client.get(sources)).json() == []

    env.session.add(RAGSourceRole(id=uuid.uuid4(), rag_source_id=source.id, access_type="view",
                                  role_id=uuid.UUID(member["roles"][0]["id"])))
    await env.session.commit()
    assert [s["name"] for s in (await env.client.get(sources)).json()] == ["Handbook"]


async def test_dashboard_counts_what_exists(env, monkeypatch):
    @asynccontextmanager
    async def database_session():
        async with env.new_session() as session:
            yield session

    monkeypatch.setattr(monitoring, "get_database_session", database_session)
    env.session.add_all([
        Agent(id=uuid.uuid4(), name="A", type="conversational", status=AgentStatus.ACTIVE),
        Agent(id=uuid.uuid4(), name="B", type="conversational", status=AgentStatus.DRAFT),
        Agent(id=uuid.uuid4(), name="C", type="conversational", status=AgentStatus.ACTIVE, is_deleted=True),
        Chain(id=uuid.uuid4(), name="W", status=ChainStatus.ACTIVE),
    ])
    await env.session.commit()

    stats = (await env.client.get(f"{API}/monitoring/stats")).json()

    assert stats["agents"] == {"total": 2, "active": 1, "inactive": 1}
    assert stats["workflows"] == {"total": 1, "active": 1, "completed": 0}


def test_only_services_of_this_install_are_checked(monkeypatch):
    monkeypatch.delenv("TOOL_RUNNER_URL", raising=False)
    assert list(monitoring.HealthChecker._external_service_urls()) == ["mcp-bridge"]
    monkeypatch.setenv("TOOL_RUNNER_URL", "http://tool-runner:8080")
    assert monitoring.HealthChecker._external_service_urls()["tool-runner"] == "http://tool-runner:8080/health"


async def test_sampling_the_cpu_does_not_hold_up_other_checks(monkeypatch):
    """It did, and the database check then looked over a second slow."""
    monkeypatch.setattr(monitoring.psutil, "cpu_percent", lambda interval: time.sleep(0.5) or 1.0)
    checker = monitoring.HealthChecker()
    sampling = asyncio.create_task(checker._check_system_resources())
    start = time.monotonic()
    await asyncio.sleep(0.01)
    assert time.monotonic() - start < 0.3
    assert (await sampling)["cpu_percent"] == 1.0
