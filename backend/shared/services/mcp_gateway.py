"""MCP server registry.

Stores MCP server configurations, introspects them with the SDK client
(shared/services/mcp_client.py) and keeps one Tool row per tool a server
offers, so agents can be given MCP tools like any other tool. There are no
long-lived connections: every operation opens a connection and closes it.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import get_database_session
from ..logging.config import get_logger
from ..models.audit import AuditEventType
from ..models.mcp_oauth import MCPOAuthStatus, MCPServerOAuth
from ..models.tool import (
    AUTH_CONFIG_PUBLIC_KEYS,
    MCPServer,
    MCPServerRequest,
    MCPServerResponse,
    MCPServerStatus,
    Tool,
    ToolStatus,
    ToolType,
    open_secrets_deep,
    seal_secrets,
)
from ..core.outbound import validate_outbound_url
from . import mcp_client, mcp_oauth
from .mcp_client import MCPConfigError, MCPOAuthConfig, MCPServerConfig
from .mcp_oauth import AuthorizationRequired, OAuthCallbackError

logger = get_logger(__name__)

__all__ = [
    "MCPGatewayService", "MCPServerStatus", "MCPConfigError", "AuthorizationRequired", "OAuthCallbackError",
    "sync_discovered_tools", "call_mcp_tool",
]

# Fields whose change means the stored discovery is stale.
CONNECTION_FIELDS = {"base_url", "protocol", "auth_config", "env_vars"}
# Fields whose change makes a stored OAuth grant useless (tokens are bound to
# the server URL, the client registration to the auth settings).
OAUTH_FIELDS = {"base_url", "auth_config"}
_PUBLIC_AUTH_KEYS = frozenset(AUTH_CONFIG_PUBLIC_KEYS)


def _record_failure(server: MCPServer, exc: BaseException) -> None:
    """Status and last_error after a failed connection."""
    needs_auth = mcp_oauth.find_exception(exc, AuthorizationRequired)
    if needs_auth is not None:
        server.status = MCPServerStatus.AUTHORIZATION_REQUIRED
        server.last_error = str(needs_auth)
    else:
        server.status = MCPServerStatus.ERROR
        server.last_error = str(exc) or type(exc).__name__
    server.error_count = (server.error_count or 0) + 1


def _check_oauth_transport(transport: str, auth_config: Optional[Dict[str, Any]]) -> None:
    if mcp_client.is_oauth(auth_config) and transport not in (mcp_client.STREAMABLE_HTTP, mcp_client.SSE):
        raise MCPConfigError("OAuth works with the streamable-http and sse transports only")


class DatabaseRecord:
    @staticmethod
    def of(row: MCPServerOAuth) -> Dict[str, Any]:
        return mcp_oauth.DatabaseOAuthStore._as_dict(row)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def mcp_tool_registry_name(server_name: str, tool_name: str) -> str:
    return f"{server_name}_{tool_name}"


def mcp_tool_is_read_only(annotations: Optional[Dict[str, Any]]) -> bool:
    """The MCP readOnlyHint annotation (false when absent, as in the spec)."""
    return isinstance(annotations, dict) and annotations.get("readOnlyHint") is True


async def sync_discovered_tools(session: AsyncSession, server: MCPServer, discovered: List[Dict[str, Any]]) -> None:
    """Create, update or retire the Tool rows for a server's tools."""
    result = await session.execute(select(Tool).where(Tool.mcp_server_id == server.id))
    existing = {tool.mcp_tool_name: tool for tool in result.scalars().all()}
    seen = set()

    for info in discovered:
        name = info["name"]
        seen.add(name)
        tool = existing.get(name)
        if tool is None:
            tool = Tool(
                id=uuid4(),
                name=mcp_tool_registry_name(server.name, name),
                tool_type=ToolType.MCP_SERVER,
                mcp_server_id=server.id,
                mcp_tool_name=name,
                category="mcp",
                created_by=server.created_by,
                updated_by=server.updated_by,
            )
            # New MCP tools need a person's approval unless the server says
            # they only read. Later syncs keep whatever an admin chose.
            tool.requires_approval = not mcp_tool_is_read_only(info.get("annotations"))
            session.add(tool)
        tool.description = info.get("description") or info.get("title") or ""
        tool.input_schema = info.get("input_schema") or {"type": "object", "properties": {}}
        tool.output_schema = info.get("output_schema") or {}
        tool.status = ToolStatus.ACTIVE

    for name, tool in existing.items():
        if name not in seen:
            tool.status = ToolStatus.INACTIVE


async def call_mcp_tool(session: AsyncSession, tool: Tool, inputs: Dict[str, Any]) -> Dict[str, Any]:
    """Run a Tool row that points at an MCP server. Raises on failure."""
    if not tool.mcp_server_id or not tool.mcp_tool_name:
        raise MCPConfigError(f"Tool {tool.name} is not linked to an MCP server")
    server = await session.get(MCPServer, tool.mcp_server_id)
    if server is None:
        raise MCPConfigError(f"MCP server for tool {tool.name} no longer exists")

    config = MCPServerConfig.from_server(server)
    started = _now()
    server.total_requests = (server.total_requests or 0) + 1
    try:
        output = await mcp_client.call_tool(config, tool.mcp_tool_name, inputs)
    except Exception as exc:
        server.failed_requests = (server.failed_requests or 0) + 1
        needs_auth = mcp_oauth.find_exception(exc, AuthorizationRequired)
        if needs_auth is not None:
            _record_failure(server, exc)
            raise needs_auth from exc
        server.error_count = (server.error_count or 0) + 1
        server.last_error = str(exc)
        raise
    else:
        server.successful_requests = (server.successful_requests or 0) + 1
        elapsed_ms = (_now() - started).total_seconds() * 1000
        previous = server.average_response_time or 0.0
        server.average_response_time = elapsed_ms if not previous else (previous + elapsed_ms) / 2
        return output
    finally:
        if server.total_requests:
            server.success_rate = 100.0 * (server.successful_requests or 0) / server.total_requests


class MCPGatewayService:
    """CRUD and introspection for MCP server configurations."""

    async def _audit(self, session: AsyncSession, event_type: AuditEventType, action: str,
                     user_id: Optional[UUID], server: MCPServer, details: Optional[Dict[str, Any]] = None) -> None:
        try:
            from .audit import AuditService

            await AuditService(session, str(user_id) if user_id else None).log_event(
                event_type=event_type,
                action=action,
                message=f"MCP server {server.name}: {action}",
                resource_type="mcp_server",
                resource_id=str(server.id),
                resource_name=server.name,
                details={"url": server.base_url, "protocol": server.protocol, **(details or {})},
            )
        except Exception as exc:  # audit must not break the request
            logger.warning("MCP audit log failed", error=str(exc))
            await session.rollback()

    async def _introspect(self, session: AsyncSession, server: MCPServer) -> None:
        """Discover the server's tools, resources and prompts and store them."""
        try:
            config = MCPServerConfig.from_server(server)
            discovery = await mcp_client.discover(config)
        except Exception as exc:
            _record_failure(server, exc)
            await session.commit()
            raise

        server.status = MCPServerStatus.CONNECTED
        server.capabilities = discovery["capabilities"]
        server.server_info = discovery["server_info"]
        server.resources = discovery["resources"]
        server.prompts = discovery["prompts"]
        server.last_connected_at = _now()
        server.last_health_check_at = server.last_connected_at
        server.last_error = None
        await sync_discovered_tools(session, server, discovery["tools"])
        await session.commit()
        await session.refresh(server)

    async def _get(self, session: AsyncSession, server_id: UUID) -> Optional[MCPServer]:
        return await session.get(MCPServer, server_id)

    async def _responses(self, session: AsyncSession, servers: List[MCPServer]) -> List[MCPServerResponse]:
        """API responses, with OAuth status and tool counts."""
        if not servers:
            return []
        ids = [s.id for s in servers]
        oauth_rows = await session.execute(select(MCPServerOAuth).where(MCPServerOAuth.server_id.in_(ids)))
        records = {row.server_id: DatabaseRecord.of(row) for row in oauth_rows.scalars().all()}
        counts = await session.execute(
            select(Tool.mcp_server_id, func.count(Tool.id))
            .where(Tool.mcp_server_id.in_(ids), Tool.status == ToolStatus.ACTIVE)
            .group_by(Tool.mcp_server_id)
        )
        tool_counts = dict(counts.all())
        responses = []
        for server in servers:
            response = MCPServerResponse.model_validate(server)
            response.tool_count = tool_counts.get(server.id, 0)
            if mcp_client.is_oauth(server.auth_config):
                response.oauth = MCPOAuthStatus(**mcp_oauth.oauth_status(records.get(server.id)))
            responses.append(response)
        return responses

    async def _response(self, session: AsyncSession, server: MCPServer) -> MCPServerResponse:
        return (await self._responses(session, [server]))[0]

    async def create_mcp_server(self, user_id: UUID, server_request: MCPServerRequest) -> MCPServerResponse:
        data = server_request.model_dump()
        # Reject unknown transports, and private or internal URLs (SSRF), early.
        transport = mcp_client.normalize_transport(data.get("protocol"))
        if transport != mcp_client.STDIO:
            await validate_outbound_url(data["base_url"])
        _check_oauth_transport(transport, data.get("auth_config"))
        data["auth_config"] = seal_secrets({}, data.get("auth_config"), _PUBLIC_AUTH_KEYS)
        data["env_vars"] = seal_secrets({}, data.get("env_vars"))
        async with get_database_session() as session:
            duplicate = await session.execute(select(MCPServer).where(MCPServer.name == server_request.name))
            if duplicate.scalar_one_or_none():
                raise ValueError(f"MCP server with name '{server_request.name}' already exists")

            server = MCPServer(id=uuid4(), created_by=user_id, updated_by=user_id, **data)
            session.add(server)
            await session.commit()
            await session.refresh(server)
            await self._audit(session, AuditEventType.MCP_SERVER_CONNECTED, "create", user_id, server)

            if mcp_client.is_oauth(server.auth_config):
                # Nothing to discover until someone authorizes it.
                server.status = MCPServerStatus.AUTHORIZATION_REQUIRED
                await session.commit()
                await session.refresh(server)
                return await self._response(session, server)
            try:
                await self._introspect(session, server)
            except Exception as exc:
                # Saved anyway, with status=error, so the user can fix it.
                logger.warning("New MCP server could not be introspected", server_id=str(server.id), error=str(exc))
                await session.refresh(server)
            return await self._response(session, server)

    async def introspect_existing_server(self, user_id: UUID, server_id: UUID) -> MCPServerResponse:
        async with get_database_session() as session:
            server = await self._get(session, server_id)
            if server is None:
                raise ValueError("Server not found")
            await self._introspect(session, server)
            return await self._response(session, server)

    async def get_mcp_server(self, user_id: UUID, server_id: UUID) -> Optional[MCPServerResponse]:
        async with get_database_session() as session:
            server = await self._get(session, server_id)
            return await self._response(session, server) if server else None

    async def list_mcp_servers(
        self,
        user_id: UUID,
        status: Optional[MCPServerStatus] = None,
        category: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[MCPServerResponse]:
        async with get_database_session() as session:
            query = select(MCPServer)
            if status:
                query = query.where(MCPServer.status == status)
            query = query.order_by(MCPServer.created_at.desc()).offset(offset).limit(limit)
            result = await session.execute(query)
            return await self._responses(session, list(result.scalars().all()))

    async def update_mcp_server(self, user_id: UUID, server_id: UUID, server_request: MCPServerRequest) -> MCPServerResponse:
        async with get_database_session() as session:
            server = await self._get(session, server_id)
            if server is None:
                raise ValueError(f"MCP server with ID {server_id} not found")

            update = server_request.model_dump(exclude_unset=True)
            update = {k: v for k, v in update.items() if v is not None or k == "description"}
            transport = mcp_client.normalize_transport(update.get("protocol", server.protocol))
            if transport != mcp_client.STDIO and update.get("base_url"):
                await validate_outbound_url(update["base_url"])
            if "auth_config" in update:
                update["auth_config"] = seal_secrets(server.auth_config, update["auth_config"], _PUBLIC_AUTH_KEYS)
            if "env_vars" in update:
                update["env_vars"] = seal_secrets(server.env_vars, update["env_vars"])
            _check_oauth_transport(transport, update.get("auth_config", server.auth_config))

            def _differs(key):
                if key in ("auth_config", "env_vars"):
                    return open_secrets_deep(getattr(server, key)) != open_secrets_deep(update[key])
                return getattr(server, key) != update[key]

            changed = {k for k in update if hasattr(server, k) and _differs(k)}
            for key in changed:
                setattr(server, key, update[key])
            server.updated_by = user_id
            if changed & OAUTH_FIELDS:
                await session.execute(delete(MCPServerOAuth).where(MCPServerOAuth.server_id == server.id))
                if mcp_client.is_oauth(server.auth_config):
                    server.status = MCPServerStatus.AUTHORIZATION_REQUIRED
            await session.commit()
            await session.refresh(server)
            await self._audit(session, AuditEventType.MCP_SERVER_CONNECTED, "update", user_id, server,
                              {"changed": sorted(changed)})

            if changed & CONNECTION_FIELDS and server.status != MCPServerStatus.AUTHORIZATION_REQUIRED:
                try:
                    await self._introspect(session, server)
                except Exception as exc:
                    logger.warning("Updated MCP server could not be introspected", server_id=str(server.id), error=str(exc))
                    await session.refresh(server)
            return await self._response(session, server)

    async def delete_mcp_server(self, user_id: UUID, server_id: UUID) -> bool:
        async with get_database_session() as session:
            server = await self._get(session, server_id)
            if server is None:
                return False
            await self._audit(session, AuditEventType.MCP_SERVER_DISCONNECTED, "delete", user_id, server)
            # Tools go with the server (ON DELETE CASCADE).
            await session.delete(server)
            await session.commit()
            return True

    # -- OAuth -------------------------------------------------------------

    async def _oauth_server(self, session: AsyncSession, server_id: UUID) -> MCPServer:
        server = await self._get(session, server_id)
        if server is None:
            raise LookupError("Server not found")
        if not mcp_client.is_oauth(server.auth_config):
            raise MCPConfigError("This server does not use OAuth. Set its authentication to OAuth first.")
        return server

    async def start_oauth(self, user_id: UUID, server_id: UUID):
        """Begin an authorization; returns (authorization_url, expires_at)."""
        async with get_database_session() as session:
            server = await self._oauth_server(session, server_id)
            config = MCPServerConfig.from_server(server)
        redirect = await mcp_oauth.start_authorization(config.url, config.oauth, user_id)
        return redirect.url, redirect.expires_at

    async def complete_oauth(self, user_id: UUID, callback) -> MCPServerResponse:
        """Finish an authorization from the redirect, then discover the server's tools."""

        async def server_for(server_id: UUID):
            async with get_database_session() as session:
                server = await self._oauth_server(session, server_id)
                config = MCPServerConfig.from_server(server)
                return config.url, config.oauth

        server_id = await mcp_oauth.complete_authorization(callback, user_id, server_for)
        async with get_database_session() as session:
            server = await self._get(session, server_id)
            await self._audit(session, AuditEventType.MCP_SERVER_CONNECTED, "oauth_authorized", user_id, server)
            try:
                await self._introspect(session, server)
            except Exception as exc:
                logger.warning("MCP server could not be introspected after authorization",
                               server_id=str(server_id), error=str(exc))
                await session.refresh(server)
            return await self._response(session, server)

    async def revoke_oauth(self, user_id: UUID, server_id: UUID) -> MCPServerResponse:
        """Forget the server's tokens and client registration."""
        async with get_database_session() as session:
            server = await self._oauth_server(session, server_id)
            await session.execute(delete(MCPServerOAuth).where(MCPServerOAuth.server_id == server.id))
            server.status = MCPServerStatus.AUTHORIZATION_REQUIRED
            server.updated_by = user_id
            await session.commit()
            await session.refresh(server)
            await self._audit(session, AuditEventType.MCP_SERVER_DISCONNECTED, "oauth_revoked", user_id, server)
            return await self._response(session, server)

    async def _config_for(self, server_id: UUID) -> MCPServerConfig:
        async with get_database_session() as session:
            server = await self._get(session, server_id)
            if server is None:
                raise LookupError("Server not found")
            return MCPServerConfig.from_server(server)

    async def read_resource(self, server_id: UUID, uri: str) -> Dict[str, Any]:
        return await mcp_client.read_resource(await self._config_for(server_id), uri)

    async def get_prompt(self, server_id: UUID, name: str, arguments: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        return await mcp_client.get_prompt(await self._config_for(server_id), name, arguments)
