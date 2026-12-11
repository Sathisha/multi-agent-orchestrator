"""MCP client built on the official SDK.

Each operation opens a short-lived connection, does its work and closes. The
SDK negotiates the protocol version: it tries the stateless 2026-07-28
``server/discover`` exchange first and falls back to the ``initialize``
handshake for older servers.

Transports:

* ``streamable-http`` (default; ``http`` and ``https`` are aliases)
* ``sse``: the legacy HTTP+SSE transport, for servers that only speak it
* ``stdio``: runs ``base_url`` as a local command. Off unless
  ``MCP_STDIO_ENABLED`` is set, because the command runs on the backend host.
* ``websocket``: newline-delimited JSON-RPC over a WebSocket. Not part of
  the MCP spec; kept for the bundled mcp-bridge container.

Authentication for the HTTP transports is either static headers (bearer
token, API key, basic) or OAuth per the MCP authorization spec
(``auth_config.type == "oauth"``, see shared/services/mcp_oauth.py). Every
HTTP request, including OAuth discovery and token requests, goes through the
SSRF guard in shared/core/outbound.py.
"""

from __future__ import annotations

import base64
import json
import shlex
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Dict, List, Mapping, Optional, Tuple

import anyio
import httpx2
import mcp.types as mcp_types
from mcp import Client, StdioServerParameters
from mcp.client.sse import sse_client
from mcp.client.streamable_http import streamable_http_client
from mcp.shared._httpx_utils import MCP_DEFAULT_SSE_READ_TIMEOUT, MCP_DEFAULT_TIMEOUT
from mcp.shared.message import SessionMessage

from ..config.settings import get_settings
from ..core.encryption import decrypt_secret
from ..core.outbound import validate_outbound_url
from ..logging.config import get_logger

logger = get_logger(__name__)

CLIENT_INFO = mcp_types.Implementation(name="multi-agent-orchestrator", version="0.2.0")

STREAMABLE_HTTP = "streamable-http"
SSE = "sse"
STDIO = "stdio"
WEBSOCKET = "websocket"

_TRANSPORT_ALIASES = {
    "": STREAMABLE_HTTP,
    "http": STREAMABLE_HTTP,
    "https": STREAMABLE_HTTP,
    "streamable-http": STREAMABLE_HTTP,
    "streamable_http": STREAMABLE_HTTP,
    "sse": SSE,
    "stdio": STDIO,
    "websocket": WEBSOCKET,
    "ws": WEBSOCKET,
    "wss": WEBSOCKET,
}

SUPPORTED_TRANSPORTS = (STREAMABLE_HTTP, SSE, STDIO, WEBSOCKET)


class MCPConfigError(ValueError):
    """The stored server configuration can't be used."""


class MCPToolError(RuntimeError):
    """The server ran the tool and reported an error (isError)."""


def normalize_transport(protocol: Optional[str]) -> str:
    key = (protocol or "").strip().lower()
    if key not in _TRANSPORT_ALIASES:
        raise MCPConfigError(
            f"Unsupported MCP transport '{protocol}'. Use one of: {', '.join(SUPPORTED_TRANSPORTS)}"
        )
    return _TRANSPORT_ALIASES[key]


OAUTH = "oauth"


def open_secrets(values: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """Decrypt the values of a stored auth_config or env_vars dict.

    Secrets are stored as ``enc:v1:...``; values without the prefix (rows
    saved before encryption, and non-secret keys) come back as they are.
    """
    return {k: decrypt_secret(v) if isinstance(v, str) else v for k, v in (values or {}).items()}


def auth_headers(auth_config: Optional[Mapping[str, Any]]) -> Dict[str, str]:
    """HTTP headers for a server's auth_config.

    Supported shapes: {"type": "bearer", "token"}, {"type": "api_key",
    "api_key", "key_name" or "header_name"}, {"type": "basic", "username",
    "password"}, plus an optional "headers" dict that is sent as is.
    {"type": "oauth"} adds no headers: the OAuth provider does.
    """
    config = open_secrets(auth_config)
    headers: Dict[str, str] = {}
    auth_type = (config.get("type") or "").lower()
    if auth_type == "bearer" and config.get("token"):
        headers["Authorization"] = f"Bearer {config['token']}"
    elif auth_type == "api_key" and config.get("api_key"):
        name = config.get("header_name") or config.get("key_name") or "X-API-Key"
        headers[name] = str(config["api_key"])
    elif auth_type == "basic" and config.get("username"):
        raw = f"{config['username']}:{config.get('password', '')}".encode()
        headers["Authorization"] = "Basic " + base64.b64encode(raw).decode()
    extra = config.get("headers")
    if isinstance(extra, Mapping):
        headers.update({str(k): str(decrypt_secret(v) if isinstance(v, str) else v) for k, v in extra.items()})
    return headers


@dataclass(frozen=True)
class MCPOAuthConfig:
    """OAuth settings for one server (auth_config type "oauth").

    ``client_id`` (and ``client_secret``) are for a client registered with the
    authorization server by hand; without them the client uses a Client ID
    Metadata Document or dynamic client registration.
    """

    server_id: Any
    client_id: Optional[str] = None
    client_secret: Optional[str] = field(default=None, repr=False)
    scope: Optional[str] = None
    token_endpoint_auth_method: Optional[str] = None

    @classmethod
    def from_auth_config(cls, server_id: Any, auth_config: Optional[Mapping[str, Any]]) -> "MCPOAuthConfig":
        config = open_secrets(auth_config)
        return cls(
            server_id=server_id,
            client_id=(config.get("client_id") or "").strip() or None,
            client_secret=config.get("client_secret") or None,
            scope=(config.get("scope") or "").strip() or None,
            token_endpoint_auth_method=config.get("token_endpoint_auth_method") or None,
        )


def is_oauth(auth_config: Optional[Mapping[str, Any]]) -> bool:
    return ((auth_config or {}).get("type") or "").lower() == OAUTH


async def _check_request_url(request: httpx2.Request) -> None:
    await validate_outbound_url(str(request.url))


def guarded_http_client(
    headers: Optional[Dict[str, str]] = None,
    timeout: Optional[httpx2.Timeout] = None,
    auth: Optional[httpx2.Auth] = None,
) -> httpx2.AsyncClient:
    """An httpx2 client for MCP traffic that refuses private and internal
    addresses on every request it sends: redirects and the OAuth flow's
    discovery, registration and token requests included.

    Same defaults as the SDK's ``create_mcp_http_client`` (usable as its
    ``httpx_client_factory``).
    """
    if timeout is None:
        timeout = httpx2.Timeout(MCP_DEFAULT_TIMEOUT, read=MCP_DEFAULT_SSE_READ_TIMEOUT)
    kwargs: Dict[str, Any] = {"timeout": timeout, "event_hooks": {"request": [_check_request_url]}}
    if headers is not None:
        kwargs["headers"] = headers
    if auth is not None:
        kwargs["auth"] = auth
    return httpx2.AsyncClient(**kwargs)


@dataclass(frozen=True)
class MCPServerConfig:
    """How to reach one MCP server."""

    transport: str = STREAMABLE_HTTP
    url: str = ""
    headers: Mapping[str, str] = field(default_factory=dict)
    command: str = ""
    args: Tuple[str, ...] = ()
    env: Mapping[str, str] = field(default_factory=dict)
    timeout_seconds: Optional[float] = None
    oauth: Optional[MCPOAuthConfig] = None

    @classmethod
    def from_server(cls, server: Any) -> "MCPServerConfig":
        """Build from an MCPServer row (or anything with the same attributes)."""
        transport = normalize_transport(getattr(server, "protocol", None))
        base_url = (getattr(server, "base_url", "") or "").strip()
        if not base_url:
            raise MCPConfigError("MCP server has no URL or command")
        if transport == STDIO:
            parts = shlex.split(base_url)
            return cls(
                transport=STDIO,
                command=parts[0],
                args=tuple(parts[1:]),
                env=open_secrets(getattr(server, "env_vars", None)),
            )
        if not base_url.startswith(("http://", "https://", "ws://", "wss://")):
            raise MCPConfigError(f"MCP server URL must start with http(s):// or ws(s)://, got '{base_url}'")
        auth_config = getattr(server, "auth_config", None)
        oauth = None
        if is_oauth(auth_config):
            if transport not in (STREAMABLE_HTTP, SSE):
                raise MCPConfigError("OAuth works with the streamable-http and sse transports only")
            oauth = MCPOAuthConfig.from_auth_config(getattr(server, "id", None), auth_config)
        return cls(
            transport=transport,
            url=base_url,
            headers=auth_headers(auth_config),
            oauth=oauth,
        )


def _timeout(config: MCPServerConfig) -> float:
    if config.timeout_seconds:
        return float(config.timeout_seconds)
    return float(get_settings().mcp.timeout_seconds)


@asynccontextmanager
async def websocket_transport(url: str, headers: Optional[Mapping[str, str]] = None):
    """JSON-RPC over a WebSocket, one message per frame (mcp-bridge)."""
    from websockets.asyncio.client import connect as ws_connect

    read_writer, read_stream = anyio.create_memory_object_stream[SessionMessage | Exception](0)
    write_stream, write_reader = anyio.create_memory_object_stream[SessionMessage](0)

    async with ws_connect(url, additional_headers=dict(headers or {}), max_size=None) as ws:

        async def ws_reader():
            async with read_writer:
                async for frame in ws:
                    text = frame.decode() if isinstance(frame, bytes) else frame
                    for line in text.splitlines():
                        if not line.strip():
                            continue
                        try:
                            message = mcp_types.jsonrpc_message_adapter.validate_json(line, by_name=False)
                        except ValueError as exc:
                            await read_writer.send(exc)
                            continue
                        await read_writer.send(SessionMessage(message))

        async def ws_writer():
            async with write_reader:
                async for session_message in write_reader:
                    await ws.send(session_message.message.model_dump_json(by_alias=True, exclude_unset=True))

        async with anyio.create_task_group() as tg:
            tg.start_soon(ws_reader)
            tg.start_soon(ws_writer)
            try:
                yield read_stream, write_stream
            finally:
                tg.cancel_scope.cancel()


@asynccontextmanager
async def open_client(config: MCPServerConfig) -> AsyncIterator[Client]:
    """Connect to a server and yield a ready SDK Client."""
    timeout = _timeout(config)
    if config.transport != STDIO:
        # Refuse private and internal addresses (SSRF); see shared/core/outbound.py.
        await validate_outbound_url(config.url)
    auth: Optional[httpx2.Auth] = None
    if config.oauth is not None:
        from .mcp_oauth import ServerOAuthProvider

        auth = ServerOAuthProvider(config.url, config.oauth)
    async with AsyncExitStack() as stack:
        if config.transport == STREAMABLE_HTTP:
            http_client = await stack.enter_async_context(
                guarded_http_client(headers=dict(config.headers), timeout=httpx2.Timeout(timeout), auth=auth)
            )
            target: Any = streamable_http_client(config.url, http_client=http_client)
        elif config.transport == SSE:
            target = sse_client(
                config.url, headers=dict(config.headers), timeout=timeout,
                httpx_client_factory=guarded_http_client, auth=auth,
            )
        elif config.transport == WEBSOCKET:
            target = websocket_transport(config.url, config.headers)
        elif config.transport == STDIO:
            if not get_settings().mcp.stdio_enabled:
                raise MCPConfigError("stdio MCP servers are turned off. Set MCP_STDIO_ENABLED=true to allow them.")
            target = StdioServerParameters(
                command=config.command, args=list(config.args), env=dict(config.env) or None
            )
        else:
            raise MCPConfigError(f"Unsupported MCP transport '{config.transport}'")

        client = Client(target, read_timeout_seconds=timeout, client_info=CLIENT_INFO, cache=None)
        await stack.enter_async_context(client)
        yield client


# ---------------------------------------------------------------------------
# Result conversion
# ---------------------------------------------------------------------------

def _dump(model: Any) -> Any:
    if hasattr(model, "model_dump"):
        return model.model_dump(mode="json", by_alias=True, exclude_none=True)
    return model


def content_to_text(blocks: List[Any]) -> str:
    """Flatten MCP content blocks to the text a model reads."""
    parts: List[str] = []
    for block in blocks or []:
        kind = getattr(block, "type", None)
        if kind == "text":
            parts.append(block.text)
        elif kind in ("image", "audio"):
            parts.append(f"[{kind}: {block.mime_type}]")
        elif kind == "resource":
            resource = block.resource
            text = getattr(resource, "text", None)
            parts.append(text if text is not None else f"[resource: {resource.uri}]")
        elif kind == "resource_link":
            parts.append(f"[resource link: {block.uri}]")
        else:
            parts.append(json.dumps(_dump(block), default=str))
    return "\n".join(parts)


def tool_result_to_output(result: mcp_types.CallToolResult) -> Dict[str, Any]:
    """CallToolResult -> the outputs dict stored on a tool execution.

    Raises MCPToolError when the server flagged the result as an error.
    """
    text = content_to_text(result.content)
    if result.is_error:
        raise MCPToolError(text or "MCP tool reported an error")
    output: Dict[str, Any] = {"content": text}
    if result.structured_content is not None:
        output["structured_content"] = result.structured_content
    return output


# ---------------------------------------------------------------------------
# Operations
# ---------------------------------------------------------------------------

async def _paginate(fetch, attr: str) -> List[Any]:
    items: List[Any] = []
    cursor: Optional[str] = None
    while True:
        page = await fetch(cursor=cursor)
        items.extend(getattr(page, attr))
        cursor = page.next_cursor
        if not cursor:
            return items


def _capability_names(capabilities: Optional[mcp_types.ServerCapabilities]) -> List[str]:
    if capabilities is None:
        return []
    return [name for name in ("tools", "resources", "prompts", "logging", "completions") if getattr(capabilities, name, None)]


async def discover_with_client(client: Client) -> Dict[str, Any]:
    """Tools, resources and prompts from a connected client."""
    capabilities = client.server_capabilities
    names = _capability_names(capabilities)

    tools = []
    if "tools" in names:
        for tool in await _paginate(client.list_tools, "tools"):
            tools.append({
                "name": tool.name,
                "title": tool.title,
                "description": tool.description or "",
                "input_schema": tool.input_schema or {"type": "object", "properties": {}},
                "output_schema": tool.output_schema or {},
                "annotations": _dump(tool.annotations) if tool.annotations else {},
            })

    resources = []
    if "resources" in names:
        for resource in await _paginate(client.list_resources, "resources"):
            resources.append({
                "uri": str(resource.uri),
                "name": resource.name,
                "description": resource.description,
                "mime_type": resource.mime_type,
            })

    prompts = []
    if "prompts" in names:
        for prompt in await _paginate(client.list_prompts, "prompts"):
            prompts.append({
                "name": prompt.name,
                "description": prompt.description,
                "arguments": [_dump(a) for a in (prompt.arguments or [])],
            })

    info = client.server_info
    server_info = {"protocol_version": client.protocol_version}
    if info is not None:
        server_info.update({"name": info.name, "title": info.title, "version": info.version})
    if client.instructions:
        server_info["instructions"] = client.instructions

    return {
        "tools": tools,
        "resources": resources,
        "prompts": prompts,
        "server_info": server_info,
        "capabilities": names,
    }


async def discover(config: MCPServerConfig) -> Dict[str, Any]:
    async with open_client(config) as client:
        return await discover_with_client(client)


async def call_tool(config: MCPServerConfig, name: str, arguments: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    async with open_client(config) as client:
        result = await client.call_tool(name, arguments or {})
    return tool_result_to_output(result)


async def read_resource(config: MCPServerConfig, uri: str) -> Dict[str, Any]:
    async with open_client(config) as client:
        result = await client.read_resource(uri)
    return {"contents": [_dump(c) for c in result.contents]}


async def get_prompt(config: MCPServerConfig, name: str, arguments: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    async with open_client(config) as client:
        result = await client.get_prompt(name, arguments or {})
    return _dump(result)
