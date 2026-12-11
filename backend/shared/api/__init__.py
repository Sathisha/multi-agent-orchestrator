"""
API module initialization.

This module provides centralized API router registration and configuration.
"""

from fastapi import APIRouter
from .auth import router as auth_router
from .api_keys import router as api_keys_router
from .agent import router as agent_router
from .agent_executor import router as agent_executor_router
from .tool_registry import router as tool_registry_router
from .audit import router as audit_router
from .llm_models import router as llm_models_router
from .v1.endpoints.chains import router as chains_router
from .v1.endpoints.chat import router as chat_router

from .mcp_gateway import router as mcp_gateway_router
from .mcp_gateway import public_router as mcp_oauth_public_router
from .mcp_bridge_discovery import router as mcp_bridge_discovery_router
from .roles import router as roles_router
from .workflow import router as workflow_router

from fastapi import Depends
from .dependencies import permission_policy, require_authentication

# Public routes: login, register, token refresh and password reset.
# The auth router's other routes check the user themselves.
api_router = APIRouter()
api_router.include_router(auth_router)
# The OAuth Client ID Metadata Document, fetched by MCP authorization servers.
api_router.include_router(mcp_oauth_public_router)

# Everything else requires a logged-in user (or an API key on routes
# marked with @accepts_api_key). New routers go here, so they are
# protected by default.
protected_router = APIRouter(dependencies=[Depends(require_authentication)])
# Each router also gets a permission policy: (permission for reads,
# permission for writes); None means any logged-in user. Endpoints that
# need something else use @requires_permission. Roles and the permissions
# they hold are seeded in alembic/versions/b7c1d2e3f4a5_seed_default_roles.py.
ADMIN = "system.configure"


def _mount(router, read, write, **kwargs):
    protected_router.include_router(
        router, dependencies=[Depends(permission_policy(read, write))], **kwargs
    )


from .agent_templates import router as agent_templates_router
from .rag import router as rag_router
# Monitoring (detailed health and status stay behind login; the
# unauthenticated liveness check is GET /health on the app itself)
from .monitoring import router as monitoring_router
from .guardrails import router as guardrails_router
from .tool_approvals import router as tool_approvals_router

_mount(roles_router, None, "role.manage")
_mount(workflow_router, "workflow.view", "workflow.manage")
_mount(api_keys_router, None, None)  # each user manages their own keys
_mount(agent_router, "agent.view", "agent.manage")
_mount(agent_executor_router, "agent.view", "agent.execute")
_mount(tool_registry_router, "agent.view", ADMIN)
_mount(llm_models_router, "agent.view", ADMIN)
_mount(chains_router, "workflow.view", "workflow.manage")
_mount(chat_router, "agent.view", "agent.execute")
_mount(agent_templates_router, "agent.view", "agent.create")
_mount(audit_router, ADMIN, ADMIN)
_mount(mcp_gateway_router, "agent.view", ADMIN)
_mount(mcp_bridge_discovery_router, "agent.view", ADMIN)
_mount(rag_router, "agent.view", "agent.manage")
_mount(monitoring_router, ADMIN, ADMIN)
_mount(guardrails_router, "agent.view", "agent.execute")
_mount(tool_approvals_router, "tool.approve", "tool.approve")

api_router.include_router(protected_router)

__all__ = ["api_router"]
