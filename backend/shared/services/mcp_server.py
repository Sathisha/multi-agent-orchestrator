"""MCP server: this platform's agents and chains as MCP tools.

Served at ``/mcp`` over Streamable HTTP (stateless, MCP 2026-07-28 with the
older handshake still accepted) when ``MCP_SERVER_ENABLED=true``.

* Callers authenticate with one of this platform's API keys, as
  ``Authorization: Bearer <key>`` or ``X-API-Key: <key>``. The key owner's
  roles apply, narrowed by the key's own permission list if it has one.
* Active agents are listed to callers with ``agent.execute``; active chains
  to callers with ``workflow.execute``.
* Calls go through the normal execution paths
  (``AgentExecutorService.execute_agent`` and
  ``ChainOrchestratorService.execute_chain``), so guardrails, tool limits,
  audit logging and tracing apply unchanged.
"""

from __future__ import annotations

import json
import re
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple
from uuid import UUID

import mcp.types as mcp_types
from mcp.server.lowlevel import Server
from sqlalchemy import select
from starlette.responses import JSONResponse

from ..database import get_database_session
from ..logging.config import get_logger
from ..models.agent import Agent, AgentStatus
from ..models.chain import Chain, ChainExecutionStatus, ChainStatus
from .run_recovery import RunLeaseLost
from .tool_approval import describe_waiting

logger = get_logger(__name__)

AGENT_PERMISSION = "agent.execute"
CHAIN_PERMISSION = "workflow.execute"

AGENT_INPUT_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "message": {"type": "string", "description": "The message for the agent"},
        "session_id": {"type": "string", "description": "Optional conversation id, to keep memory across calls"},
    },
    "required": ["message"],
}

CHAIN_DEFAULT_INPUT_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {"message": {"type": "string", "description": "Input for the first step of the chain"}},
    "required": ["message"],
}


@dataclass
class Caller:
    user_id: UUID
    permissions: Set[str] = field(default_factory=set)
    is_admin: bool = False
    key_permissions: Optional[Set[str]] = None  # None: the key adds no limit

    def can(self, permission: str) -> bool:
        if self.key_permissions is not None and permission not in self.key_permissions:
            return False
        return self.is_admin or permission in self.permissions


_caller: ContextVar[Optional[Caller]] = ContextVar("mcp_caller", default=None)


SCOPE_KEY = "mcp.caller"


def current_caller(ctx: Any = None) -> Caller:
    """The authenticated caller, from the HTTP request (or the context var)."""
    request = getattr(ctx, "request", None)
    scope = getattr(request, "scope", None) or {}
    caller = scope.get(SCOPE_KEY) or _caller.get()
    if caller is None:  # the auth middleware always sets it
        raise PermissionError("Not authenticated")
    return caller


# ---------------------------------------------------------------------------
# Tool names
# ---------------------------------------------------------------------------

def _slug(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", (name or "").lower()).strip("_")
    return slug[:48] or "unnamed"


def _suffix(record_id: UUID) -> str:
    return UUID(str(record_id)).hex[-8:]


def tool_names(kind: str, records: List[Tuple[UUID, str]]) -> Dict[str, UUID]:
    """Stable, readable tool names: ``agent_support_bot``. Clashes get an id suffix."""
    counts: Dict[str, int] = {}
    for _, name in records:
        base = f"{kind}_{_slug(name)}"
        counts[base] = counts.get(base, 0) + 1
    names: Dict[str, UUID] = {}
    for record_id, name in records:
        base = f"{kind}_{_slug(name)}"
        tool = base if counts[base] == 1 else f"{base}_{_suffix(record_id)}"
        names[tool] = record_id
    return names


async def _load_agents(session) -> List[Agent]:
    result = await session.execute(
        select(Agent).where(Agent.status == AgentStatus.ACTIVE, Agent.is_deleted.is_(False)).order_by(Agent.name)
    )
    return list(result.scalars().all())


async def _load_chains(session) -> List[Chain]:
    result = await session.execute(
        select(Chain).where(Chain.status == ChainStatus.ACTIVE, Chain.is_deleted.is_(False)).order_by(Chain.name)
    )
    return list(result.scalars().all())


async def _catalog(session, caller: Caller) -> Dict[str, Tuple[str, Any]]:
    """tool name -> ("agent" | "chain", record), limited to what the caller may run."""
    catalog: Dict[str, Tuple[str, Any]] = {}
    if caller.can(AGENT_PERMISSION):
        agents = await _load_agents(session)
        by_id = {a.id: a for a in agents}
        for name, agent_id in tool_names("agent", [(a.id, a.name) for a in agents]).items():
            catalog[name] = ("agent", by_id[agent_id])
    if caller.can(CHAIN_PERMISSION):
        chains = await _load_chains(session)
        by_id = {c.id: c for c in chains}
        for name, chain_id in tool_names("chain", [(c.id, c.name) for c in chains]).items():
            catalog[name] = ("chain", by_id[chain_id])
    return catalog


def _tool_for(name: str, kind: str, record: Any) -> mcp_types.Tool:
    if kind == "agent":
        description = record.description or f"Run the agent '{record.name}'."
        schema = AGENT_INPUT_SCHEMA
    else:
        description = record.description or f"Run the workflow '{record.name}'."
        schema = record.input_schema if (record.input_schema or {}).get("properties") else CHAIN_DEFAULT_INPUT_SCHEMA
    return mcp_types.Tool(
        name=name,
        title=record.name,
        description=description,
        input_schema=schema,
        annotations=mcp_types.ToolAnnotations(read_only_hint=False, open_world_hint=True),
    )


# ---------------------------------------------------------------------------
# Handlers
# ---------------------------------------------------------------------------

async def list_tools(ctx, _params) -> mcp_types.ListToolsResult:
    caller = current_caller(ctx)
    async with get_database_session() as session:
        catalog = await _catalog(session, caller)
    return mcp_types.ListToolsResult(tools=[_tool_for(name, kind, rec) for name, (kind, rec) in catalog.items()])


def _text_result(text: str, structured: Optional[Dict[str, Any]] = None, is_error: bool = False) -> mcp_types.CallToolResult:
    return mcp_types.CallToolResult(
        content=[mcp_types.TextContent(type="text", text=text)],
        structured_content=structured,
        is_error=is_error,
    )


def _waiting_text(approvals) -> str:
    return (
        f"The run is waiting for {describe_waiting(approvals)}. It continues on its own once "
        "someone responds."
    )


async def _run_agent(session, agent: Agent, arguments: Dict[str, Any], caller: Caller) -> mcp_types.CallToolResult:
    from .agent_executor import AgentExecutorService, ExecutionStatus

    message = arguments.get("message")
    if not isinstance(message, str) or not message.strip():
        return _text_result("'message' is required", is_error=True)
    config = {"session_id": arguments["session_id"]} if isinstance(arguments.get("session_id"), str) else None

    executor = AgentExecutorService(session)
    result = await executor.execute_agent(str(agent.id), {"message": message}, config=config, user_id=str(caller.user_id))
    output = result.output_data or {}
    if result.status == ExecutionStatus.COMPLETED:
        return _text_result(str(output.get("content", "")), {"execution_id": result.execution_id, "status": "completed"})
    status = getattr(result.status, "value", result.status)
    if result.status == ExecutionStatus.AWAITING_APPROVAL:
        approval = output.get("approval") or {}
        return _text_result(
            _waiting_text([approval]),
            {"execution_id": result.execution_id, "status": status, "approvals": [approval]},
        )
    return _text_result(
        result.error_message or f"Agent run {status}",
        {"execution_id": result.execution_id, "status": status},
        is_error=True,
    )


async def _run_chain(session, chain: Chain, arguments: Dict[str, Any], caller: Caller) -> mcp_types.CallToolResult:
    from ..api.v1.endpoints.chains import get_chain_orchestrator_service

    orchestrator = get_chain_orchestrator_service()
    execution = await orchestrator.execute_chain(
        session, chain.id, dict(arguments), execution_name="mcp", user_id=caller.user_id
    )
    status = getattr(execution.status, "value", execution.status)
    structured = {"execution_id": str(execution.id), "status": status, "output": execution.output_data or {}}
    if execution.status == ChainExecutionStatus.COMPLETED:
        return _text_result(json.dumps(execution.output_data or {}, default=str), structured)
    if execution.status == ChainExecutionStatus.AWAITING_APPROVAL:
        approvals = [
            r["approval"] for k, r in (execution.node_results or {}).items()
            if not k.startswith("__") and isinstance(r, dict) and r.get("awaiting_approval")
        ]
        structured["approvals"] = approvals
        return _text_result(
            _waiting_text(approvals) + f" Poll GET /api/v1/chains/executions/{execution.id}/status for the result.",
            structured,
        )
    return _text_result(execution.error_message or f"Chain run {status}", structured, is_error=True)


async def call_tool(ctx, params: mcp_types.CallToolRequestParams) -> mcp_types.CallToolResult:
    caller = current_caller(ctx)
    arguments = dict(params.arguments or {})
    async with get_database_session() as session:
        catalog = await _catalog(session, caller)
        entry = catalog.get(params.name)
        if entry is None:
            # Unknown, inactive, or not allowed: the same answer for all three.
            return _text_result(f"Unknown tool '{params.name}'", is_error=True)
        kind, record = entry
        logger.info("MCP server call", tool=params.name, kind=kind, user_id=str(caller.user_id))
        try:
            if kind == "agent":
                return await _run_agent(session, record, arguments, caller)
            return await _run_chain(session, record, arguments, caller)
        except RunLeaseLost:
            return _text_result("The run was stopped before it finished", is_error=True)
        except Exception as exc:
            logger.error("MCP server call failed", tool=params.name, error=str(exc))
            return _text_result(f"{kind.capitalize()} run failed: {type(exc).__name__}", is_error=True)


def build_server(version: str = "") -> Server:
    return Server(
        "multi-agent-orchestrator",
        version=version,
        title="Multi-agent orchestrator",
        instructions="Each tool runs one agent or workflow (chain) of this platform. Agents take a 'message'.",
        on_list_tools=list_tools,
        on_call_tool=call_tool,
    )


# ---------------------------------------------------------------------------
# Authentication (ASGI middleware in front of the MCP app)
# ---------------------------------------------------------------------------

def _api_key_from(headers: Dict[bytes, bytes]) -> Optional[str]:
    key = headers.get(b"x-api-key")
    if key:
        return key.decode()
    auth = headers.get(b"authorization", b"").decode()
    if auth.lower().startswith("bearer "):
        return auth[7:].strip() or None
    return None


async def resolve_caller(api_key: str) -> Optional[Caller]:
    from .api_key import APIKeyService
    from .auth import AuthService
    from .rbac import RBACService

    async with get_database_session() as session:
        record = await APIKeyService(session).validate_api_key(api_key)
        if record is None:
            return None
        user = await AuthService(session).get_user_by_id(record.user_id)
        if user is None or not user.is_active:
            return None
        permissions = await RBACService(session).get_user_permissions(user.id)
        key_permissions = set(record.permissions) if record.permissions else None
        return Caller(user.id, set(permissions), bool(user.is_system_admin), key_permissions)


class APIKeyAuthMiddleware:
    """401 unless the request carries a valid API key; sets the caller for handlers."""

    def __init__(self, app, resolver=resolve_caller):
        self.app = app
        self.resolver = resolver

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        key = _api_key_from(dict(scope.get("headers") or []))
        caller = await self.resolver(key) if key else None
        if caller is None:
            response = JSONResponse(
                {"error": "invalid_token", "error_description": "A valid API key is required"},
                status_code=401,
                headers={"WWW-Authenticate": 'Bearer realm="mcp"'},
            )
            await response(scope, receive, send)
            return
        scope[SCOPE_KEY] = caller
        token = _caller.set(caller)
        try:
            await self.app(scope, receive, send)
        finally:
            _caller.reset(token)


def create_app(version: str = "", resolver=resolve_caller):
    """The ASGI app to mount at /mcp, and the server whose session manager
    must run for the app's lifetime (``async with server.session_manager.run()``)."""
    from mcp.server.transport_security import TransportSecuritySettings

    server = build_server(version)
    app = server.streamable_http_app(
        streamable_http_path="/",
        stateless_http=True,
        json_response=True,
        # Every request needs an API key, and the backend sits behind its own
        # host and CORS rules, so the localhost-only DNS-rebinding check would
        # only lock out real deployments.
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
    return APIKeyAuthMiddleware(app, resolver), server
