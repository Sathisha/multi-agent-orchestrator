"""Warnings about models OpenAI is shutting down, and that nothing we ship uses one."""

import re
import uuid
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from main import app
from shared.api.dependencies import require_authentication
from shared.database.connection import Base, get_async_db
from shared.models.agent import Agent, AgentStatus
from shared.models.chain import Chain, ChainNode
from shared.models.llm_model import LLMModel
from shared.services.agent_templates import AgentTemplateService
from shared.services.llm_providers.retirements import OPENAI_RETIREMENTS, find_retirement
from shared.services.model_retirement import ModelRetirementService

URL = "/api/v1/llm-models/retirements"
OLD = {"llm_provider": "openai", "model_name": "gpt-4o"}
NEW = {"llm_provider": "openai", "model_name": "gpt-6-luna"}


@pytest.mark.parametrize("model, shutdown", [
    ("gpt-4o", date(2027, 1, 14)),
    ("GPT-4o-mini-2024-07-18", date(2027, 1, 14)),
    ("gpt-4.1-2025-04-14", date(2027, 1, 14)),
    ("gpt-4o-2024-05-13", date(2026, 10, 23)),  # this snapshot went before gpt-4o
    ("ft:gpt-4.1-mini-2025-04-14:acme::abc123", date(2027, 1, 14)),
    ("gpt-3.5-turbo-0125", date(2026, 10, 23)),
])
def test_shutdown_dates(model, shutdown):
    assert find_retirement("openai", model).shutdown_date == shutdown


@pytest.mark.parametrize("provider, model", [
    ("openai", "gpt-6-luna"), ("openai", "gpt-4o-audio"), ("openai", ""),
    ("azure-openai", "gpt-4o"), ("ollama", "gpt-4o"),
])
def test_other_models_are_not_flagged(provider, model):
    assert find_retirement(provider, model) is None


def test_a_model_is_shut_down_from_the_date_on():
    retirement = find_retirement("openai", "gpt-4o")
    assert not retirement.is_shut_down(date(2027, 1, 13))
    assert retirement.is_shut_down(date(2027, 1, 14))


def test_recommended_replacements_are_not_retiring():
    assert not [r.replacement for r in OPENAI_RETIREMENTS.values() if find_retirement("openai", r.replacement)]


def test_shipped_templates_and_seed_data_use_no_retiring_model():
    templates = [t.default_config.model for t in AgentTemplateService.list_templates()]
    seed = Path(__file__).parents[2] / "seed_data.py"
    seeded = re.findall(r'"model(?:_name)?": "([^"]+)"', seed.read_text())
    assert templates and seeded
    assert not [m for m in templates + seeded if find_retirement("openai", m)]


@pytest.fixture
async def env(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path}/test.db", poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async def database():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            yield db

    acting = SimpleNamespace(id=uuid.uuid4(), is_system_admin=True)
    app.dependency_overrides[require_authentication] = lambda: acting
    app.dependency_overrides[get_async_db] = database
    async with AsyncSession(engine, expire_on_commit=False) as session:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            async def add(*rows):
                session.add_all(rows)
                await session.commit()

            yield SimpleNamespace(session=session, client=client, acting=acting, add=add)
    app.dependency_overrides.clear()
    await engine.dispose()


def _agent(name, config, **fields):
    return Agent(id=uuid.uuid4(), name=name, type="conversational", status=AgentStatus.ACTIVE,
                 version="1.0", config=config, **fields)


def _workflow(name, agent, node_config, **fields):
    chain = Chain(id=uuid.uuid4(), name=name, **fields)
    return chain, ChainNode(chain_id=chain.id, node_id="n1", label="Draft", agent_id=agent.id, config=node_config)


async def test_lists_the_agents_and_steps_to_change(env):
    old = _agent("Old", OLD)
    fallback = _agent("Fallback", {**NEW, "fallback_model": OLD})
    fine = _agent("Fine", NEW)
    chain, node = _workflow("Flow", fine, {"model_name": "gpt-4o"})
    follows, follows_node = _workflow("Follows its agent", old, {"timeout_seconds": 5})
    gone, gone_node = _workflow("Deleted flow", fine, OLD, is_deleted=True)
    await env.add(old, fallback, fine, _agent("Deleted", OLD, is_deleted=True),
                  _agent("Local", {"llm_provider": "ollama", "model_name": "gpt-4o"}))
    await env.add(chain, follows, gone)
    await env.add(node, follows_node, gone_node)

    response = await env.client.get(URL)

    assert response.status_code == 200, response.text
    [item] = response.json()
    assert (item["model"], item["shutdown_date"], item["replacement"]) == ("gpt-4o", "2027-01-14", "gpt-6-luna")
    assert item["configured"] is False and item["replacement_configured"] is False
    assert [(u["type"], u["name"], u["step"], u["role"]) for u in item["used_by"]] == [
        ("agent", "Fallback", None, "fallback"),
        ("agent", "Old", None, "model"),
        ("workflow", "Flow", "Draft", "model"),
    ]
    assert item["used_by"][2]["id"] == str(chain.id)


async def test_configured_models_are_listed_even_when_unused(env):
    await env.add(LLMModel(name="gpt-4.1", provider="openai"), LLMModel(name="gpt-6-luna", provider="openai"),
                  LLMModel(name="gpt-5", provider="openai"))

    items = await ModelRetirementService(env.session).list_retirements(day=date(2026, 12, 24))

    assert [(i.model, i.is_shut_down, i.configured, i.replacement_configured) for i in items] == [
        ("gpt-5", True, True, False), ("gpt-4.1", False, True, True),
    ]


async def test_models_on_another_server_are_not_flagged(env, monkeypatch):
    await env.add(LLMModel(name="gpt-4o", provider="openai", api_base="http://localhost:1234/v1"), _agent("Old", OLD))
    service = ModelRetirementService(env.session)
    assert await service.list_retirements() == []

    await env.add(_agent("Other", {**OLD, "model_name": "gpt-4.1"}))
    assert [i.model for i in await service.list_retirements()] == ["gpt-4.1"]
    monkeypatch.setenv("OPENAI_BASE_URL", "http://vllm:8000/v1")
    assert await service.list_retirements() == []


async def test_workflow_names_need_workflow_view(env, monkeypatch):
    fine = _agent("Fine", NEW)
    chain, node = _workflow("Secret flow", fine, OLD)
    await env.add(fine)
    await env.add(chain)
    await env.add(node)

    async def only_agents(user, permission, db):
        return permission == "agent.view"
    monkeypatch.setattr("shared.api.dependencies.has_permission", only_agents)
    monkeypatch.setattr("shared.api.llm_models.has_permission", only_agents)

    response = await env.client.get(URL)

    assert response.status_code == 200 and response.json() == []
