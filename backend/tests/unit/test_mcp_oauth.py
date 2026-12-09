"""MCP OAuth against a real SDK server that is also its own authorization server.

Covers the whole flow: the 401 and discovery, dynamic client registration,
the authorization redirect, the callback, token use, refresh after expiry,
and the callback's checks (single use, same user, issuer).
"""

import secrets
import socket
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import httpx2
import pytest
import uvicorn
from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    RefreshToken,
    construct_redirect_uri,
)
from mcp.server.auth.settings import AuthSettings, ClientRegistrationOptions
from mcp.server.mcpserver import MCPServer
from mcp.shared.auth import OAuthToken

from shared.core.encryption import decrypt_secret, is_encrypted
from shared.models.tool import SECRET_MASK, MCPServerResponse, open_secrets_deep, seal_secrets
from shared.services import mcp_client, mcp_oauth
from shared.services.mcp_client import MCPConfigError, MCPServerConfig, auth_headers
from shared.services.mcp_oauth import AuthorizationRequired, OAuthCallbackError


@pytest.fixture(autouse=True)
def _trust_localhost(monkeypatch):
    monkeypatch.setenv("OUTBOUND_ALLOWED_PRIVATE_HOSTS", "127.0.0.1")


class MemoryStore:
    def __init__(self):
        self.records = {}

    async def load(self, server_id):
        record = self.records.get(server_id)
        return dict(record) if record else None

    async def save(self, server_id, **fields):
        self.records.setdefault(server_id, {"server_id": server_id}).update(fields)

    async def find_pending(self, hashed_state):
        for record in self.records.values():
            if record.get("pending_state_hash") == hashed_state:
                return dict(record)
        return None

    async def delete(self, server_id):
        self.records.pop(server_id, None)


@pytest.fixture
def store(monkeypatch):
    memory = MemoryStore()
    monkeypatch.setattr(mcp_oauth, "_default_store", memory)
    return memory


class FakeAuthorizationServer:
    """Minimal in-memory OAuth 2.1 server that approves every request."""

    def __init__(self, access_ttl=3600):
        self.clients = {}
        self.codes = {}
        self.access = {}
        self.refresh = {}
        self.access_ttl = access_ttl
        self.refreshes = 0

    async def get_client(self, client_id):
        return self.clients.get(client_id)

    async def register_client(self, client_info):
        self.clients[client_info.client_id] = client_info

    async def authorize(self, client, params):
        code = secrets.token_urlsafe(24)
        self.codes[code] = AuthorizationCode(
            code=code, scopes=params.scopes or [], expires_at=time.time() + 300,
            client_id=client.client_id, code_challenge=params.code_challenge,
            redirect_uri=params.redirect_uri,
            redirect_uri_provided_explicitly=params.redirect_uri_provided_explicitly,
            resource=params.resource,
        )
        return construct_redirect_uri(str(params.redirect_uri), code=code, state=params.state)

    async def load_authorization_code(self, client, code):
        return self.codes.get(code)

    def _issue(self, client_id, scopes, resource):
        access, refresh = secrets.token_urlsafe(16), secrets.token_urlsafe(16)
        self.access[access] = AccessToken(token=access, client_id=client_id, scopes=scopes,
                                          expires_at=int(time.time()) + self.access_ttl, resource=resource)
        self.refresh[refresh] = RefreshToken(token=refresh, client_id=client_id, scopes=scopes, resource=resource)
        return OAuthToken(access_token=access, expires_in=self.access_ttl, refresh_token=refresh,
                          scope=" ".join(scopes))

    async def exchange_authorization_code(self, client, code):
        self.codes.pop(code.code)
        return self._issue(client.client_id, code.scopes, code.resource)

    async def load_refresh_token(self, client, token):
        return self.refresh.get(token)

    async def exchange_refresh_token(self, client, token, scopes):
        self.refreshes += 1
        self.refresh.pop(token.token)
        return self._issue(client.client_id, scopes or token.scopes, token.resource)

    async def load_access_token(self, token):
        found = self.access.get(token)
        if found and found.expires_at and found.expires_at < time.time():
            return None
        return found

    async def revoke_token(self, token):
        self.access.pop(getattr(token, "token", ""), None)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def oauth_server():
    port = _free_port()
    base = f"http://127.0.0.1:{port}"
    provider = FakeAuthorizationServer()
    server = MCPServer(
        "oauth-server",
        auth_server_provider=provider,
        auth=AuthSettings(
            issuer_url=base,
            resource_server_url=f"{base}/mcp",
            validate_token_resource=True,
            required_scopes=["mcp"],
            client_registration_options=ClientRegistrationOptions(enabled=True, valid_scopes=["mcp"]),
        ),
    )

    @server.tool(description="Add two numbers")
    def add(a: int, b: int) -> int:
        return a + b

    app = server.streamable_http_app()
    uv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="on"))
    thread = threading.Thread(target=uv.run, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not uv.started and time.time() < deadline:
        time.sleep(0.05)
    assert uv.started, "test MCP server did not start"
    yield SimpleNamespace(url=f"{base}/mcp", provider=provider)
    uv.should_exit = True
    thread.join(timeout=5)


def _row(url, **auth):
    return SimpleNamespace(id=uuid.uuid4(), base_url=url, protocol="streamable-http",
                           auth_config={"type": "oauth", **auth}, env_vars={})


async def _authorize(config, user_id, store):
    """Start, follow the authorization URL like a browser, and return the callback."""
    redirect = await mcp_oauth.start_authorization(config.url, config.oauth, user_id)
    async with httpx2.AsyncClient() as browser:
        response = await browser.get(redirect.url)
    assert response.status_code in (302, 303, 307), response.text
    location = urlsplit(response.headers["location"])
    assert f"{location.scheme}://{location.netloc}{location.path}" == "http://localhost:3000/mcp/oauth/callback"
    query = {k: v[0] for k, v in parse_qs(location.query).items()}
    return SimpleNamespace(state=query.get("state"), code=query.get("code"), iss=query.get("iss"),
                           error=query.get("error"), error_description=query.get("error_description"))


def _server_for(config):
    async def server_for(_server_id):
        return config.url, config.oauth
    return server_for


async def test_full_flow_with_refresh(oauth_server, store):
    row = _row(oauth_server.url)
    config = MCPServerConfig.from_server(row)
    user = uuid.uuid4()

    with pytest.raises(BaseException) as info:
        await mcp_client.discover(config)
    assert mcp_oauth.find_exception(info.value, AuthorizationRequired) is not None

    callback = await _authorize(config, user, store)
    pending = store.records[row.id]
    assert pending["pending_state_hash"] == mcp_oauth.state_hash(callback.state)
    assert pending["registration"] == mcp_oauth.DYNAMIC

    server_id = await mcp_oauth.complete_authorization(callback, user, _server_for(config))
    assert server_id == row.id
    record = store.records[row.id]
    assert record["pending"] is None and record["pending_state_hash"] is None
    assert record["authorized_by"] == user
    assert record["oauth_metadata"]["issuer"].rstrip("/") == urlsplit(oauth_server.url)._replace(path="").geturl()
    status = mcp_oauth.oauth_status(record)
    assert status["authorized"] and status["refreshable"] and status["scope"] == "mcp"

    discovery = await mcp_client.discover(config)
    assert [t["name"] for t in discovery["tools"]] == ["add"]
    assert (await mcp_client.call_tool(config, "add", {"a": 2, "b": 3}))["content"] == "5"

    # Expired: the stored refresh token gets a new access token, which is stored.
    old_tokens = record["tokens"]
    record["token_expires_at"] = datetime.now(timezone.utc) - timedelta(minutes=1)
    before = oauth_server.provider.refreshes
    assert (await mcp_client.call_tool(config, "add", {"a": 1, "b": 1}))["content"] == "2"
    assert oauth_server.provider.refreshes == before + 1
    assert store.records[row.id]["tokens"] != old_tokens
    assert store.records[row.id]["token_expires_at"] > datetime.now(timezone.utc)

    # The state is single use.
    with pytest.raises(OAuthCallbackError, match="unknown or was already used"):
        await mcp_oauth.complete_authorization(callback, user, _server_for(config))


async def test_callback_checks_user_and_issuer(oauth_server, store):
    row = _row(oauth_server.url)
    config = MCPServerConfig.from_server(row)
    user = uuid.uuid4()

    callback = await _authorize(config, user, store)
    with pytest.raises(OAuthCallbackError, match="another user"):
        await mcp_oauth.complete_authorization(callback, uuid.uuid4(), _server_for(config))

    callback = await _authorize(config, user, store)
    callback.iss = "https://evil.example"
    with pytest.raises(OAuthCallbackError, match="expected authorization server"):
        await mcp_oauth.complete_authorization(callback, user, _server_for(config))
    # A failed callback still uses up the state.
    assert store.records[row.id]["pending_state_hash"] is None

    callback = await _authorize(config, user, store)
    callback.code, callback.error, callback.error_description = None, "access_denied", "User said no"
    with pytest.raises(OAuthCallbackError, match="access_denied"):
        await mcp_oauth.complete_authorization(callback, user, _server_for(config))


async def test_expired_pending_authorization(oauth_server, store):
    row = _row(oauth_server.url)
    config = MCPServerConfig.from_server(row)
    user = uuid.uuid4()
    callback = await _authorize(config, user, store)
    store.records[row.id]["pending_expires_at"] = datetime.now(timezone.utc) - timedelta(seconds=1)
    with pytest.raises(OAuthCallbackError, match="expired"):
        await mcp_oauth.complete_authorization(callback, user, _server_for(config))


async def test_server_without_oauth_is_reported(store, monkeypatch):
    def client(timeout=None, auth=None, headers=None):
        transport = httpx2.MockTransport(lambda request: httpx2.Response(200, json={"jsonrpc": "2.0", "id": 1}))
        return httpx2.AsyncClient(transport=transport, auth=auth, timeout=timeout)

    monkeypatch.setattr(mcp_oauth, "guarded_http_client", client)
    config = MCPServerConfig.from_server(_row("https://mcp.example.com/mcp"))
    with pytest.raises(OAuthCallbackError, match="without asking for authorization"):
        await mcp_oauth.start_authorization(config.url, config.oauth, uuid.uuid4())


async def test_guarded_client_refuses_private_addresses(monkeypatch):
    monkeypatch.setenv("OUTBOUND_ALLOWED_PRIVATE_HOSTS", "")
    async with mcp_client.guarded_http_client() as client:
        with pytest.raises(Exception, match="private or reserved"):
            await client.get("http://169.254.169.254/latest/meta-data/")


def test_oauth_needs_an_http_transport():
    row = SimpleNamespace(id=uuid.uuid4(), base_url="ws://mcp-bridge:8000/mcp/x", protocol="websocket",
                          auth_config={"type": "oauth"}, env_vars={})
    with pytest.raises(MCPConfigError, match="OAuth"):
        MCPServerConfig.from_server(row)


def test_pre_registered_client_is_used():
    config = MCPServerConfig.from_server(_row("https://mcp.example.com/mcp", client_id="abc", client_secret="s3cret",
                                              scope="read"))
    info = mcp_oauth._pre_registered(config.oauth)
    assert info.client_id == "abc"
    assert info.client_secret == "s3cret"
    assert info.token_endpoint_auth_method == "client_secret_post"
    assert "s3cret" not in repr(config.oauth)


def test_client_metadata_document(monkeypatch):
    assert mcp_oauth.client_metadata_document() is None
    settings = SimpleNamespace(mcp=SimpleNamespace(
        oauth_client_metadata_url="https://agents.example.com/api/v1/mcp-oauth/client-metadata.json",
        oauth_redirect_url="https://agents.example.com/mcp/oauth/callback",
        oauth_client_name="Orchestrator",
    ))
    monkeypatch.setattr(mcp_oauth, "get_settings", lambda: settings)
    document = mcp_oauth.client_metadata_document()
    assert document["client_id"] == settings.mcp.oauth_client_metadata_url
    assert document["redirect_uris"] == ["https://agents.example.com/mcp/oauth/callback"]
    assert document["application_type"] == "web"
    assert document["token_endpoint_auth_method"] == "none"


def test_secrets_are_encrypted_and_masked():
    sealed = seal_secrets({}, {"type": "bearer", "token": "t0ken", "headers": {"X-Extra": "x"}},
                          frozenset({"type"}))
    assert sealed["type"] == "bearer"
    assert is_encrypted(sealed["token"]) and is_encrypted(sealed["headers"]["X-Extra"])
    assert auth_headers(sealed) == {"Authorization": "Bearer t0ken", "X-Extra": "x"}

    # Masked values keep the stored secret; legacy plaintext gets encrypted.
    resealed = seal_secrets({"token": "legacy"}, {"type": "bearer", "token": SECRET_MASK}, frozenset({"type"}))
    assert decrypt_secret(resealed["token"]) == "legacy"
    assert open_secrets_deep(resealed) == {"type": "bearer", "token": "legacy"}

    # A pasted ciphertext is stored as text, never decrypted as someone else's secret.
    pasted = seal_secrets({}, {"token": sealed["token"]})
    assert decrypt_secret(pasted["token"]) == sealed["token"]

    env = seal_secrets({}, {"API_KEY": "k"})
    row = SimpleNamespace(base_url="python server.py", protocol="stdio", auth_config={}, env_vars=env)
    assert MCPServerConfig.from_server(row).env == {"API_KEY": "k"}


def test_response_masks_oauth_secrets():
    now = datetime.now(timezone.utc)
    response = MCPServerResponse(
        id=uuid.uuid4(), name="x", description=None, base_url="https://mcp.example.com/mcp", version="1",
        status="authorization_required", protocol="streamable-http", capabilities=[],
        auth_config={"type": "oauth", "client_id": "abc", "client_secret": "enc:v1:zzz", "scope": "read"},
        last_connected_at=None, error_count=0, created_at=now,
    )
    assert response.auth_config == {"type": "oauth", "client_id": "abc", "client_secret": SECRET_MASK, "scope": "read"}
