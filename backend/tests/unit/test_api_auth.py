"""
Every API route requires authentication unless it is on the public allow-list,
and LLM API keys are never returned by the API.
"""

import re
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.routing import APIRoute
import httpx

from shared.api import api_router
from shared.api import dependencies as auth_deps
from shared.api.auth import get_current_user
from shared.database.connection import get_async_db
from shared.schemas.llm_model import LLMModelResponse

# Routes that must work without a login. Keep this list short.
PUBLIC_ROUTES = {
    ("POST", "/auth/register"),
    ("POST", "/auth/login"),
    ("POST", "/auth/refresh"),
    # MCP authorization servers fetch this (OAuth Client ID Metadata Document).
    ("GET", "/mcp-oauth/client-metadata.json"),
}


async def _no_db():
    yield MagicMock()


@pytest.fixture
def app():
    app = FastAPI()
    app.include_router(api_router)
    app.dependency_overrides[get_async_db] = _no_db
    return app


@pytest.fixture
async def client(app):
    # httpx.AsyncClient rather than TestClient: the pinned httpx (0.28) no
    # longer accepts the `app=` argument that this Starlette's TestClient uses.
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


def _api_routes(router, prefix=""):
    """Yield (full_path, route) for every APIRoute, however deeply included.

    Newer FastAPI keeps each included router as one nested entry in
    `router.routes` instead of copying its routes up, so walk the tree.
    """
    for route in router.routes:
        if isinstance(route, APIRoute):
            yield prefix + route.path, route
        elif hasattr(route, "original_router"):
            yield from _api_routes(route.original_router, prefix + route.include_context.prefix)


def _protected_routes():
    for path, route in _api_routes(api_router):
        for method in sorted(route.methods):
            if (method, path) not in PUBLIC_ROUTES:
                yield method, path


def _fill(path: str) -> str:
    return re.sub(r"\{[^}]+\}", str(uuid.uuid4()), path)


def test_route_inventory_is_not_empty():
    assert len(list(_protected_routes())) > 100


@pytest.mark.parametrize("method,path", list(_protected_routes()))
async def test_route_rejects_anonymous_requests(client, method, path):
    response = await client.request(method, _fill(path))
    assert response.status_code in (401, 403), (
        f"{method} {path} answered {response.status_code} without credentials"
    )


@pytest.mark.parametrize("path", ["/llm-models/", f"/llm-models/{uuid.uuid4()}"])
async def test_api_key_alone_cannot_read_llm_models(client, path):
    response = await client.get(path, headers={"X-API-Key": "anything"})
    assert response.status_code == 401


async def test_reset_password_requires_admin(app, client):
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        is_system_admin=False
    )
    response = await client.post(
        "/auth/reset-password",
        json={"email": "someone@example.com", "new_password": "NewPassw0rd!"},
    )
    assert response.status_code == 403


async def test_reset_password_rejects_anonymous_requests(client):
    response = await client.post(
        "/auth/reset-password",
        json={"email": "someone@example.com", "new_password": "NewPassw0rd!"},
    )
    assert response.status_code in (401, 403)


def _request_for(endpoint, headers):
    return SimpleNamespace(scope={"endpoint": endpoint}, headers=headers)


async def test_api_key_accepted_only_on_marked_endpoints(monkeypatch):
    sentinel = object()

    async def fake_get_api_key(key, db):
        return sentinel

    monkeypatch.setattr(auth_deps, "get_api_key", fake_get_api_key)

    @auth_deps.accepts_api_key
    async def marked():
        pass

    async def unmarked():
        pass

    headers = {"X-API-Key": "k"}
    assert (
        await auth_deps.require_authentication(_request_for(marked, headers), None, None)
        is sentinel
    )
    with pytest.raises(HTTPException) as exc:
        await auth_deps.require_authentication(_request_for(unmarked, headers), None, None)
    assert exc.value.status_code == 401


def test_llm_model_response_never_contains_api_key():
    model = SimpleNamespace(
        id=uuid.uuid4(),
        name="gpt",
        provider="openai",
        api_base=None,
        description=None,
        is_default=False,
        config={},
        api_key="sk-live-secret",
    )
    body = LLMModelResponse.model_validate(model, from_attributes=True).model_dump_json(
        by_alias=True
    )
    assert "sk-live-secret" not in body
    assert '"api_key"' not in body
    assert '"has_api_key":true' in body
