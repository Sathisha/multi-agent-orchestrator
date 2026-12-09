"""
Role checks on every API route, closed self-registration, encrypted LLM API
keys and masked MCP server secrets.
"""

import re
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute

from shared.api import api_router
from shared.api import auth as auth_api
from shared.api import dependencies as auth_deps
from shared.core import encryption
from shared.database.connection import get_async_db
from shared.models.tool import SECRET_MASK, MCPServerResponse, open_secrets_deep, seal_secrets
from shared.services.rbac import RBACService

# Routes any logged-in user may call (no permission needed). The auth router's
# routes are public or check the user themselves (admin-only ones check
# is_system_admin), and each user manages their own API keys.
NO_PERMISSION_MODULES = {"shared.api.auth", "shared.api.api_keys"}
NO_PERMISSION_ROUTES = {
    ("GET", "/auth/roles/"),
    ("GET", "/auth/roles/{role_id}"),
    ("GET", "/mcp-oauth/client-metadata.json"),  # public, holds no data
}


async def _no_db():
    yield MagicMock()


def _api_routes(router, prefix=""):
    for route in router.routes:
        if isinstance(route, APIRoute):
            yield prefix + route.path, route
        elif hasattr(route, "original_router"):
            yield from _api_routes(route.original_router, prefix + route.include_context.prefix)


def _permission_routes():
    routes = list(_api_routes(api_router))
    # The first route registered for a method and path is the one that runs.
    seen = set()
    for path, route in routes:
        for method in sorted(route.methods):
            if (method, path) in seen:
                continue
            seen.add((method, path))
            if route.endpoint.__module__ in NO_PERMISSION_MODULES:
                continue
            if (method, path) not in NO_PERMISSION_ROUTES:
                yield method, path


def _fill(path):
    return re.sub(r"\{[^}]+\}", str(uuid.uuid4()), path)


@pytest.fixture
def app():
    app = FastAPI()
    app.include_router(api_router)
    app.dependency_overrides[get_async_db] = _no_db
    return app


@pytest.fixture
async def client(app):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture
def user_without_permissions(monkeypatch):
    user = SimpleNamespace(id=uuid.uuid4(), is_system_admin=False, is_active=True)

    async def fake_current_user(credentials, db):
        return user

    async def no_permission(self, user_id, permission):
        return False

    monkeypatch.setattr(auth_deps, "get_current_user", fake_current_user)
    monkeypatch.setattr(RBACService, "user_has_permission", no_permission)
    return user


# --- Role checks -------------------------------------------------------------

def test_permission_route_inventory_is_not_empty():
    assert len(list(_permission_routes())) > 100


@pytest.mark.parametrize("method,path", list(_permission_routes()))
async def test_route_requires_a_permission(client, user_without_permissions, method, path):
    response = await client.request(
        method, _fill(path), headers={"Authorization": "Bearer t"}
    )
    assert response.status_code == 403, (
        f"{method} {path} answered {response.status_code} for a user with no permissions"
    )


def _request(method, endpoint=None):
    return SimpleNamespace(method=method, scope={"endpoint": endpoint}, headers={})


@pytest.fixture
def granted(monkeypatch):
    """Record which permission was checked; grant only those in the set."""
    allowed = set()
    asked = []

    async def has_permission(self, user_id, permission):
        asked.append(permission)
        return permission in allowed

    monkeypatch.setattr(RBACService, "user_has_permission", has_permission)
    return allowed, asked


async def test_policy_uses_read_permission_for_get(granted):
    allowed, asked = granted
    allowed.add("agent.view")
    check = auth_deps.permission_policy("agent.view", "agent.manage")
    user = SimpleNamespace(id=uuid.uuid4(), is_system_admin=False)
    assert await check(_request("GET"), user, MagicMock()) is user
    assert asked == ["agent.view"]


async def test_policy_uses_write_permission_for_post(granted):
    allowed, asked = granted
    allowed.add("agent.view")
    check = auth_deps.permission_policy("agent.view", "agent.manage")
    user = SimpleNamespace(id=uuid.uuid4(), is_system_admin=False)
    with pytest.raises(auth_deps.HTTPException) as exc:
        await check(_request("POST"), user, MagicMock())
    assert exc.value.status_code == 403
    assert asked == ["agent.manage"]


async def test_endpoint_override_wins(granted):
    allowed, asked = granted
    allowed.add("agent.execute")

    @auth_deps.requires_permission("agent.execute")
    async def execute():
        pass

    check = auth_deps.permission_policy("agent.view", "agent.manage")
    user = SimpleNamespace(id=uuid.uuid4(), is_system_admin=False)
    assert await check(_request("POST", execute), user, MagicMock()) is user
    assert asked == ["agent.execute"]


async def test_system_admin_passes_without_lookup(granted):
    _, asked = granted
    check = auth_deps.permission_policy("system.configure", "system.configure")
    admin = SimpleNamespace(id=uuid.uuid4(), is_system_admin=True)
    assert await check(_request("DELETE"), admin, MagicMock()) is admin
    assert asked == []


def test_email_is_not_an_admin_backdoor():
    from shared.models.user import User

    user = User(email="admin@example.com", username="admin", password_hash="x", is_superuser=False)
    assert user.is_system_admin is False


# --- Self-registration ---------------------------------------------------------

async def test_self_registration_is_off_by_default(client, monkeypatch):
    monkeypatch.setattr(auth_api.settings.security, "allow_self_registration", False)
    response = await client.post(
        "/auth/register",
        json={"email": "new@example.com", "password": "Passw0rd!x", "full_name": "New"},
    )
    assert response.status_code == 403


# --- Encryption at rest ----------------------------------------------------------

@pytest.fixture
def fernet_key(monkeypatch):
    from cryptography.fernet import Fernet
    from shared.config.settings import get_settings

    key = Fernet.generate_key().decode()
    monkeypatch.setattr(get_settings().security, "encryption_key", key)
    encryption._fernet.cache_clear()
    yield key
    encryption._fernet.cache_clear()


def test_secret_round_trip(fernet_key):
    stored = encryption.encrypt_secret("sk-live-123")
    assert stored.startswith(encryption.PREFIX)
    assert "sk-live-123" not in stored
    assert encryption.decrypt_secret(stored) == "sk-live-123"


def test_encrypt_is_idempotent(fernet_key):
    stored = encryption.encrypt_secret("sk-live-123")
    assert encryption.encrypt_secret(stored) == stored


def test_legacy_plaintext_is_returned_as_is(fernet_key):
    assert encryption.decrypt_secret("sk-old-plain") == "sk-old-plain"
    assert encryption.encrypt_secret(None) is None
    assert encryption.encrypt_secret("") == ""


def test_wrong_key_returns_none(fernet_key, monkeypatch):
    from cryptography.fernet import Fernet
    from shared.config.settings import get_settings

    stored = encryption.encrypt_secret("sk-live-123")
    monkeypatch.setattr(get_settings().security, "encryption_key", Fernet.generate_key().decode())
    encryption._fernet.cache_clear()
    assert encryption.decrypt_secret(stored) is None


def test_llm_model_column_is_encrypted():
    from shared.core.encryption import EncryptedString
    from shared.models.llm_model import LLMModel

    assert isinstance(LLMModel.__table__.c.api_key.type, EncryptedString)


# --- MCP server secrets ------------------------------------------------------------

def _mcp_server(**overrides):
    data = dict(
        id=uuid.uuid4(), name="s", description=None, base_url="http://x", version="1",
        status="connected", protocol="http", capabilities=[], env_vars={"GITHUB_TOKEN": "ghp_secret"},
        auth_config={"type": "api_key", "key_name": "X-API-Key", "api_key": "mcp-secret"},
        last_connected_at=None, error_count=0, created_at=None, updated_at=None,
    )
    data.update(overrides)
    return SimpleNamespace(**data)


def test_mcp_response_masks_secrets():
    body = MCPServerResponse.model_validate(_mcp_server(), from_attributes=True).model_dump_json()
    assert "ghp_secret" not in body and "mcp-secret" not in body
    response = MCPServerResponse.model_validate(_mcp_server(), from_attributes=True)
    assert response.env_vars == {"GITHUB_TOKEN": SECRET_MASK}
    assert response.auth_config == {"type": "api_key", "key_name": "X-API-Key", "api_key": SECRET_MASK}


def test_masked_value_in_update_keeps_stored_secret():
    stored = {"type": "api_key", "api_key": "mcp-secret"}
    public = frozenset({"type"})
    assert open_secrets_deep(seal_secrets(stored, {"type": "api_key", "api_key": SECRET_MASK}, public)) == stored
    assert open_secrets_deep(seal_secrets(stored, {"type": "api_key", "api_key": "new"}, public))["api_key"] == "new"
    # A masked value for a key that was never stored is dropped, not saved.
    assert seal_secrets({}, {"TOKEN": SECRET_MASK}) == {}


# --- Current user's permissions (used by the frontend to hide pages) ---------

def _role(name, *permissions, deleted=()):
    return SimpleNamespace(
        name=name,
        permissions=[
            SimpleNamespace(name=p, is_deleted=p in deleted) for p in permissions
        ],
    )


@pytest.fixture
def signed_in(monkeypatch):
    user = SimpleNamespace(id=uuid.uuid4(), is_system_admin=False, is_active=True)
    roles = []

    async def user_roles(self, user_id):
        assert user_id == user.id
        return roles

    app_ = FastAPI()
    app_.include_router(api_router)
    app_.dependency_overrides[get_async_db] = _no_db
    app_.dependency_overrides[auth_api.get_current_user] = lambda: user
    monkeypatch.setattr(RBACService, "get_user_roles", user_roles)
    return app_, user, roles


async def _my_permissions(app_, headers=None):
    transport = httpx.ASGITransport(app=app_)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        return await c.get("/auth/me/permissions", headers=headers)


async def test_my_permissions_lists_roles_and_permissions(signed_in):
    app_, _, roles = signed_in
    roles.append(_role("view_user", "agent.view", "workflow.view"))
    roles.append(_role("standard_user", "agent.view", "agent.execute", "old.perm", deleted={"old.perm"}))

    response = await _my_permissions(app_, {"Authorization": "Bearer t"})

    assert response.status_code == 200
    assert response.json() == {
        "is_system_admin": False,
        "roles": ["standard_user", "view_user"],
        "permissions": ["agent.execute", "agent.view", "workflow.view"],
    }


async def test_my_permissions_flags_system_admin(signed_in):
    app_, user, _ = signed_in
    user.is_system_admin = True

    response = await _my_permissions(app_, {"Authorization": "Bearer t"})

    assert response.json() == {"is_system_admin": True, "roles": [], "permissions": []}


async def test_my_permissions_needs_login(app):
    response = await _my_permissions(app)
    assert response.status_code in (401, 403)
