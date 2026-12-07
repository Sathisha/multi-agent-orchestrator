"""
The "Use as API" flow: a caller starts a chain run with an API key and then
polls its status and result with the same key. The key may read the runs its
owner started, and nothing else.
"""

import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from fastapi import FastAPI

from shared.api import api_router
from shared.api import auth as auth_module
from shared.api import dependencies as auth_deps
from shared.database.connection import get_async_db
from shared.models.api_key import APIKey
from shared.models.chain import ChainExecution

OWNER_ID = uuid.uuid4()
OTHER_ID = uuid.uuid4()


def _execution(triggered_by):
    return ChainExecution(
        id=uuid.uuid4(),
        chain_id=uuid.uuid4(),
        status="completed",
        input_data={"query": "hi"},
        output_data={"answer": "hello"},
        variables={},
        node_results={},
        completed_nodes=[],
        active_edges=[],
        triggered_by=triggered_by,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )


def _result(value):
    result = MagicMock()
    result.scalar_one_or_none.return_value = value
    result.scalar_one.return_value = 0
    return result


@pytest.fixture
def state():
    return SimpleNamespace(execution=None)


@pytest.fixture
def app(state, monkeypatch):
    key = APIKey(id=uuid.uuid4(), user_id=OWNER_ID, name="k", key_hash="h", key_prefix="p")

    async def fake_get_api_key(x_api_key, db=None):
        if x_api_key != "good-key":
            from fastapi import HTTPException

            raise HTTPException(status_code=401, detail="Invalid or expired API Key")
        return key

    async def fake_user_for(principal, db):
        return SimpleNamespace(id=OWNER_ID, is_system_admin=True)

    monkeypatch.setattr(auth_deps, "get_api_key", fake_get_api_key)
    monkeypatch.setattr(auth_module, "get_api_key", fake_get_api_key)
    monkeypatch.setattr(auth_deps, "_user_for", fake_user_for)

    session = MagicMock()
    session.execute = AsyncMock(side_effect=lambda *a, **k: _result(state.execution))

    async def db():
        yield session

    app = FastAPI()
    app.include_router(api_router)
    app.dependency_overrides[get_async_db] = db
    return app


@pytest.fixture
async def client(app):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


def _paths(execution_id):
    return [
        f"/chains/executions/{execution_id}/status",
        f"/chains/executions/{execution_id}",
        f"/chains/executions/{execution_id}?view=simple",
    ]


async def test_api_key_can_poll_its_owners_execution(client, state):
    state.execution = _execution(OWNER_ID)
    for path in _paths(state.execution.id):
        response = await client.get(path, headers={"X-API-Key": "good-key"})
        assert response.status_code == 200, (path, response.text)


async def test_api_key_cannot_read_someone_elses_execution(client, state):
    state.execution = _execution(OTHER_ID)
    for path in _paths(state.execution.id):
        response = await client.get(path, headers={"X-API-Key": "good-key"})
        assert response.status_code == 404, (path, response.text)


async def test_api_key_cannot_read_execution_without_owner(client, state):
    state.execution = _execution(None)
    for path in _paths(state.execution.id):
        response = await client.get(path, headers={"X-API-Key": "good-key"})
        assert response.status_code == 404, (path, response.text)


async def test_invalid_api_key_is_rejected(client, state):
    state.execution = _execution(OWNER_ID)
    for path in _paths(state.execution.id):
        response = await client.get(path, headers={"X-API-Key": "bad-key"})
        assert response.status_code == 401, (path, response.text)


async def test_other_execution_routes_still_refuse_api_keys(client, state):
    state.execution = _execution(OWNER_ID)
    response = await client.get(
        f"/chains/executions/{state.execution.id}/logs",
        headers={"X-API-Key": "good-key"},
    )
    assert response.status_code == 401
