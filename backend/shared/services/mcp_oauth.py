"""OAuth for remote MCP servers (MCP authorization spec, 2025-06-18 onwards).

The SDK's ``OAuthClientProvider`` does discovery (RFC 9728 protected resource
metadata, RFC 8414 / OpenID Connect authorization server metadata), client
registration (Client ID Metadata Document, else dynamic registration), PKCE,
RFC 8707 resource indicators, RFC 9207 issuer checks, step-up scopes and token
refresh. It expects to finish the browser round trip inside one call, which a
web backend can't do, so ``ServerOAuthProvider`` splits it in two:

1. ``start_authorization`` sends one unauthenticated request to the server.
   The SDK handles the 401 up to the authorization redirect; there we store the
   PKCE verifier, the state's hash and the discovered metadata, and return the
   authorization URL for the browser.
2. The authorization server redirects the browser to the frontend's
   /mcp/oauth/callback page, which posts the query to
   ``POST /mcp-servers/oauth/callback``. ``complete_authorization`` checks the
   state (single use, same user, 10 minutes) and the issuer, then exchanges
   the code with the SDK's own token request code.

Everything else is the SDK's normal path: ``open_client`` attaches a
non-interactive provider that loads the stored tokens, refreshes them when
they expire and saves the new ones. If the server wants a new authorization,
the connection fails with ``AuthorizationRequired`` and the server's status
becomes ``authorization_required``.

Tokens, client registrations and the PKCE verifier are Fernet-encrypted at
rest (shared/models/mcp_oauth.py). Tokens belong to the server, not to a user:
every agent that uses the server's tools acts with the grant of whoever
authorized it, like a bearer token in auth_config.
"""

from __future__ import annotations

import hashlib
import json
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable, Dict, Optional, Protocol
from urllib.parse import urlencode, urljoin, urlsplit
from uuid import UUID

import httpx2
from mcp.client.auth import OAuthClientProvider
from mcp.client.auth.exceptions import OAuthFlowError
from mcp.client.auth.oauth2 import PKCEParameters
from mcp.client.auth.utils import is_valid_client_metadata_url, union_scopes, validate_authorization_response_iss
from mcp.shared.auth import (
    OAuthClientInformationFull,
    OAuthClientMetadata,
    OAuthMetadata,
    OAuthToken,
    ProtectedResourceMetadata,
)
from sqlalchemy import select

from ..config.settings import get_settings
from ..logging.config import get_logger
from .mcp_client import MCPOAuthConfig, guarded_http_client

logger = get_logger(__name__)

PENDING_TTL = timedelta(minutes=10)
# Sent on the probe request. Servers check the token before the body.
PROBE_PROTOCOL_VERSION = "2025-11-25"

PRE_REGISTERED = "pre-registered"
CLIENT_ID_METADATA = "client-id-metadata"
DYNAMIC = "dynamic"


class AuthorizationRequired(RuntimeError):
    """The server needs a (new) OAuth authorization by a person."""


class OAuthCallbackError(ValueError):
    """The authorization response can't be used."""


class _AuthorizationRedirect(Exception):
    def __init__(self, url: str, expires_at: datetime):
        super().__init__("authorization redirect")
        self.url = url
        self.expires_at = expires_at


class _QuietExpectedStops(logging.Filter):
    """The SDK logs every exception in its OAuth flow with a traceback. Ours
    (a needed authorization, the stop at the redirect) are expected."""

    def filter(self, record: logging.LogRecord) -> bool:
        exc = record.exc_info[1] if record.exc_info else None
        return not isinstance(exc, (AuthorizationRequired, _AuthorizationRedirect))


logging.getLogger("mcp.client.auth.oauth2").addFilter(_QuietExpectedStops())


def _now() -> datetime:
    return datetime.now(timezone.utc)


def state_hash(state: str) -> str:
    return hashlib.sha256(state.encode()).hexdigest()


def find_exception(exc: BaseException, kind: type) -> Optional[BaseException]:
    """Find ``kind`` in an exception, its exception groups and its causes."""
    seen = set()
    stack = [exc]
    while stack:
        current = stack.pop()
        if current is None or id(current) in seen:
            continue
        seen.add(id(current))
        if isinstance(current, kind):
            return current
        stack.extend(getattr(current, "exceptions", ()) or ())
        stack.append(current.__cause__)
        stack.append(current.__context__)
    return None


# ---------------------------------------------------------------------------
# Storage
# ---------------------------------------------------------------------------

class OAuthStore(Protocol):
    """Where a server's OAuth record lives. Records are dicts keyed like the
    columns of MCPServerOAuth, with secrets in clear."""

    async def load(self, server_id: UUID) -> Optional[Dict[str, Any]]: ...

    async def save(self, server_id: UUID, **fields: Any) -> None: ...

    async def find_pending(self, hashed_state: str) -> Optional[Dict[str, Any]]: ...

    async def delete(self, server_id: UUID) -> None: ...


class DatabaseOAuthStore:
    """OAuthStore on the mcp_server_oauth table, one short session per call."""

    @staticmethod
    def _as_dict(row) -> Dict[str, Any]:
        return {column.name: getattr(row, column.key) for column in row.__table__.columns}

    async def load(self, server_id: UUID) -> Optional[Dict[str, Any]]:
        from ..database import get_database_session
        from ..models.mcp_oauth import MCPServerOAuth

        async with get_database_session() as session:
            row = await session.get(MCPServerOAuth, server_id)
            return self._as_dict(row) if row else None

    async def save(self, server_id: UUID, **fields: Any) -> None:
        from ..database import get_database_session
        from ..models.mcp_oauth import MCPServerOAuth

        async with get_database_session() as session:
            row = await session.get(MCPServerOAuth, server_id)
            if row is None:
                row = MCPServerOAuth(server_id=server_id)
                session.add(row)
            for key, value in fields.items():
                setattr(row, key, value)
            await session.commit()

    async def find_pending(self, hashed_state: str) -> Optional[Dict[str, Any]]:
        from ..database import get_database_session
        from ..models.mcp_oauth import MCPServerOAuth

        async with get_database_session() as session:
            result = await session.execute(
                select(MCPServerOAuth).where(MCPServerOAuth.pending_state_hash == hashed_state)
            )
            row = result.scalar_one_or_none()
            return self._as_dict(row) if row else None

    async def delete(self, server_id: UUID) -> None:
        from ..database import get_database_session
        from ..models.mcp_oauth import MCPServerOAuth

        async with get_database_session() as session:
            row = await session.get(MCPServerOAuth, server_id)
            if row is not None:
                await session.delete(row)
                await session.commit()


_default_store: OAuthStore = DatabaseOAuthStore()


def get_store() -> OAuthStore:
    return _default_store


def set_store(store: OAuthStore) -> None:
    """Swap the store (tests)."""
    global _default_store
    _default_store = store


def _dump(model: Any) -> Optional[Dict[str, Any]]:
    return model.model_dump(mode="json", exclude_none=True) if model is not None else None


def _client_metadata(scope: Optional[str]) -> OAuthClientMetadata:
    settings = get_settings().mcp
    redirect_uri = settings.oauth_redirect_url
    host = (urlsplit(redirect_uri).hostname or "").lower()
    local = host in ("localhost", "127.0.0.1", "::1") or host.endswith(".localhost")
    return OAuthClientMetadata(
        redirect_uris=[redirect_uri],
        client_name=settings.oauth_client_name,
        grant_types=["authorization_code", "refresh_token"],
        response_types=["code"],
        token_endpoint_auth_method="none",
        # SEP-837: OIDC servers check redirect URIs against the application type.
        application_type="native" if local else "web",
        scope=scope,
    )


def client_metadata_document() -> Optional[Dict[str, Any]]:
    """This install's Client ID Metadata Document, if MCP_OAUTH_CLIENT_METADATA_URL is set."""
    settings = get_settings().mcp
    url = settings.oauth_client_metadata_url
    if not url:
        return None
    metadata = _client_metadata(None)
    return {
        "client_id": url,
        "client_name": metadata.client_name,
        "redirect_uris": [str(u) for u in metadata.redirect_uris or []],
        "grant_types": list(metadata.grant_types),
        "response_types": list(metadata.response_types),
        "token_endpoint_auth_method": "none",
        "application_type": metadata.application_type,
    }


def _pre_registered(config: MCPOAuthConfig) -> Optional[OAuthClientInformationFull]:
    if not config.client_id:
        return None
    method = config.token_endpoint_auth_method or ("client_secret_post" if config.client_secret else "none")
    return OAuthClientInformationFull(
        client_id=config.client_id,
        client_secret=config.client_secret,
        token_endpoint_auth_method=method,
        redirect_uris=[get_settings().mcp.oauth_redirect_url],
    )


class _RecordStorage:
    """The SDK's TokenStorage, writing through to the store."""

    def __init__(self, provider: "ServerOAuthProvider"):
        self._provider = provider

    async def get_tokens(self) -> Optional[OAuthToken]:
        return self._provider.context.current_tokens

    async def set_tokens(self, tokens: OAuthToken) -> None:
        expires_at = _now() + timedelta(seconds=int(tokens.expires_in)) if tokens.expires_in else None
        await self._provider.store.save(
            self._provider.config.server_id,
            tokens=tokens.model_dump_json(exclude_none=True),
            token_expires_at=expires_at,
            scope=tokens.scope,
        )

    async def get_client_info(self) -> Optional[OAuthClientInformationFull]:
        return self._provider.context.client_info

    async def set_client_info(self, client_info: OAuthClientInformationFull) -> None:
        if self._provider.config.client_id:
            return  # pre-registered clients are configured, not stored
        kind = CLIENT_ID_METADATA if client_info.client_id == self._provider.context.client_metadata_url else DYNAMIC
        await self._provider.store.save(
            self._provider.config.server_id,
            client_info=client_info.model_dump_json(exclude_none=True),
            registration=kind,
        )


class ServerOAuthProvider(OAuthClientProvider):
    """The SDK provider with persistent state and a two-request authorization.

    ``start_user_id`` set means "start an authorization": stored tokens are
    ignored and the flow stops at the redirect, which is stored as pending.
    Otherwise stored tokens are used and refreshed, and a needed authorization
    raises AuthorizationRequired.
    """

    def __init__(self, server_url: str, config: MCPOAuthConfig, store: Optional[OAuthStore] = None,
                 start_user_id: Optional[UUID] = None):
        settings = get_settings().mcp
        cimd_url = settings.oauth_client_metadata_url
        if cimd_url and not is_valid_client_metadata_url(cimd_url):
            logger.warning("MCP_OAUTH_CLIENT_METADATA_URL must be an https URL with a path; ignoring it",
                           url=cimd_url)
            cimd_url = None
        self.config = config
        self.store = store or get_store()
        self.start_user_id = start_user_id
        self.record: Dict[str, Any] = {}
        super().__init__(
            server_url=server_url,
            client_metadata=_client_metadata(config.scope),
            storage=_RecordStorage(self),
            client_metadata_url=cimd_url,
        )

    async def _initialize(self) -> None:
        record = await self.store.load(self.config.server_id) or {}
        self.record = record
        context = self.context
        context.client_info = _pre_registered(self.config)
        if context.client_info is None and record.get("client_info"):
            context.client_info = OAuthClientInformationFull.model_validate_json(record["client_info"])
        if self.start_user_id is None:
            if record.get("tokens"):
                context.current_tokens = OAuthToken.model_validate_json(record["tokens"])
                expires_at = record.get("token_expires_at")
                context.token_expiry_time = expires_at.timestamp() if expires_at else None
            if record.get("protected_resource_metadata"):
                context.protected_resource_metadata = ProtectedResourceMetadata.model_validate(
                    record["protected_resource_metadata"])
            if record.get("oauth_metadata"):
                context.oauth_metadata = OAuthMetadata.model_validate(record["oauth_metadata"])
            context.auth_server_url = record.get("auth_server_url")
        self._initialized = True

    async def _perform_authorization_code_grant(self) -> tuple[str, str]:
        if self.start_user_id is None:
            raise AuthorizationRequired(
                "This MCP server needs OAuth authorization. Open it under MCP Servers and choose Authorize."
            )
        context = self.context
        if not context.client_info:
            raise OAuthFlowError("No client registration available for authorization")
        if context.oauth_metadata and context.oauth_metadata.authorization_endpoint:
            auth_endpoint = str(context.oauth_metadata.authorization_endpoint)
        else:
            auth_endpoint = urljoin(context.get_authorization_base_url(context.server_url), "/authorize")

        # A scope configured on the server is requested on top of what the server challenged for.
        context.client_metadata.scope = union_scopes(context.client_metadata.scope, self.config.scope)

        pkce = PKCEParameters.generate()
        state = secrets.token_urlsafe(32)
        redirect_uri = str(context.client_metadata.redirect_uris[0])
        params = {
            "response_type": "code",
            "client_id": context.client_info.client_id,
            "redirect_uri": redirect_uri,
            "state": state,
            "code_challenge": pkce.code_challenge,
            "code_challenge_method": "S256",
        }
        if context.should_include_resource_param(context.protocol_version):
            params["resource"] = context.get_resource_url()  # RFC 8707
        if context.client_metadata.scope:
            params["scope"] = context.client_metadata.scope
            if "offline_access" in context.client_metadata.scope.split():
                params["prompt"] = "consent"

        expires_at = _now() + PENDING_TTL
        pending = {
            "code_verifier": pkce.code_verifier,
            "scope": context.client_metadata.scope,
            "protocol_version": context.protocol_version,
            "protected_resource_metadata": _dump(context.protected_resource_metadata),
            "oauth_metadata": _dump(context.oauth_metadata),
            "auth_server_url": context.auth_server_url,
        }
        await self.store.save(
            self.config.server_id,
            pending_state_hash=state_hash(state),
            pending_user_id=self.start_user_id,
            pending_expires_at=expires_at,
            pending=json.dumps(pending),
        )
        separator = "&" if "?" in auth_endpoint else "?"
        raise _AuthorizationRedirect(f"{auth_endpoint}{separator}{urlencode(params)}", expires_at)


# ---------------------------------------------------------------------------
# The two steps
# ---------------------------------------------------------------------------

async def start_authorization(server_url: str, config: MCPOAuthConfig, user_id: UUID,
                              store: Optional[OAuthStore] = None) -> _AuthorizationRedirect:
    """Run discovery and registration and return where to send the browser.

    Raises OAuthCallbackError if the server doesn't ask for authorization.
    """
    provider = ServerOAuthProvider(server_url, config, store, start_user_id=user_id)
    probe = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": PROBE_PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "multi-agent-orchestrator", "version": "0.2.0"},
        },
    }
    headers = {
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": PROBE_PROTOCOL_VERSION,
    }
    timeout = httpx2.Timeout(float(get_settings().mcp.timeout_seconds))
    try:
        async with guarded_http_client(timeout=timeout, auth=provider) as client:
            response = await client.post(server_url, json=probe, headers=headers)
    except Exception as exc:
        redirect = find_exception(exc, _AuthorizationRedirect)
        if redirect is not None:
            return redirect  # type: ignore[return-value]
        raise
    raise OAuthCallbackError(
        f"The server answered without asking for authorization (HTTP {response.status_code}). "
        "It may not use OAuth; try another authentication type."
    )


async def complete_authorization(
    callback: Any,
    user_id: UUID,
    server_for: Callable[[UUID], Awaitable[tuple[str, MCPOAuthConfig]]],
    store: Optional[OAuthStore] = None,
) -> UUID:
    """Finish an authorization from the redirect's query parameters.

    ``callback`` has state, code, iss, error and error_description.
    ``server_for`` returns (server URL, MCPOAuthConfig) for a server id.
    Returns the server id.
    """
    store = store or get_store()
    record = await store.find_pending(state_hash(callback.state or ""))
    if record is None:
        raise OAuthCallbackError("This authorization link is unknown or was already used. Start again.")
    server_id = record["server_id"]
    if record.get("pending_user_id") != user_id:
        raise OAuthCallbackError("This authorization was started by another user.")

    # Single use, whatever happens next.
    await store.save(server_id, pending_state_hash=None, pending_user_id=None, pending_expires_at=None, pending=None)

    expires_at = record.get("pending_expires_at")
    if expires_at is None or expires_at < _now():
        raise OAuthCallbackError("This authorization expired. Start again.")
    pending = json.loads(record["pending"])
    oauth_metadata = OAuthMetadata.model_validate(pending["oauth_metadata"]) if pending.get("oauth_metadata") else None

    # RFC 9207, before looking at anything else in the response (errors included).
    try:
        validate_authorization_response_iss(callback.iss, oauth_metadata)
    except OAuthFlowError as exc:
        raise OAuthCallbackError(f"The response did not come from the expected authorization server: {exc}")
    if callback.error:
        detail = f": {callback.error_description}" if callback.error_description else ""
        raise OAuthCallbackError(f"The authorization server refused ({callback.error}){detail}")
    if not callback.code:
        raise OAuthCallbackError("The response has no authorization code.")

    server_url, config = await server_for(server_id)
    provider = ServerOAuthProvider(server_url, config, store, start_user_id=user_id)
    await provider._initialize()
    context = provider.context
    if pending.get("protected_resource_metadata"):
        context.protected_resource_metadata = ProtectedResourceMetadata.model_validate(
            pending["protected_resource_metadata"])
    context.oauth_metadata = oauth_metadata
    context.auth_server_url = pending.get("auth_server_url")
    context.protocol_version = pending.get("protocol_version")
    context.client_metadata.scope = pending.get("scope")
    if context.client_info is None:
        raise OAuthCallbackError("The client registration for this server is gone. Start again.")

    request = await provider._exchange_token_authorization_code(callback.code, pending["code_verifier"])
    timeout = httpx2.Timeout(float(get_settings().mcp.timeout_seconds))
    async with guarded_http_client(timeout=timeout) as client:
        response = await client.send(request)
        try:
            await provider._handle_token_response(response)  # stores the tokens
        except Exception as exc:
            raise OAuthCallbackError(f"Token request failed: {exc}")

    await store.save(
        server_id,
        protected_resource_metadata=pending.get("protected_resource_metadata"),
        oauth_metadata=pending.get("oauth_metadata"),
        auth_server_url=pending.get("auth_server_url"),
        protocol_version=pending.get("protocol_version"),
        registration=PRE_REGISTERED if config.client_id else record.get("registration") or DYNAMIC,
        authorized_at=_now(),
        authorized_by=user_id,
    )
    return server_id


def oauth_status(record: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """The public part of a record (MCPOAuthStatus fields)."""
    if not record or not record.get("tokens"):
        return {"authorized": False, "registration": (record or {}).get("registration")}
    tokens = OAuthToken.model_validate_json(record["tokens"])
    metadata = record.get("oauth_metadata") or {}
    return {
        "authorized": True,
        "authorized_at": record.get("authorized_at"),
        "expires_at": record.get("token_expires_at"),
        "refreshable": bool(tokens.refresh_token),
        "scope": record.get("scope") or tokens.scope,
        "issuer": metadata.get("issuer"),
        "registration": record.get("registration"),
    }
