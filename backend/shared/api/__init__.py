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
from .mcp_bridge_discovery import router as mcp_bridge_discovery_router
from .users import router as users_router
from .roles import router as roles_router
from .workflow import router as workflow_router

from fastapi import Depends
from .dependencies import require_authentication

# Public routes: login, register, token refresh and password reset.
# The auth router's other routes check the user themselves.
api_router = APIRouter()
api_router.include_router(auth_router)

# Everything else requires a logged-in user (or an API key on routes
# marked with @accepts_api_key). New routers go here, so they are
# protected by default.
protected_router = APIRouter(dependencies=[Depends(require_authentication)])
protected_router.include_router(users_router, prefix="/auth")
protected_router.include_router(roles_router)
protected_router.include_router(workflow_router)
protected_router.include_router(api_keys_router)
protected_router.include_router(agent_router)
protected_router.include_router(agent_executor_router)
protected_router.include_router(tool_registry_router)
protected_router.include_router(llm_models_router)
protected_router.include_router(chains_router)
protected_router.include_router(chat_router)
from .agent_templates import router as agent_templates_router
protected_router.include_router(agent_templates_router)
protected_router.include_router(audit_router)
protected_router.include_router(mcp_gateway_router)
protected_router.include_router(mcp_bridge_discovery_router)

from .rag import router as rag_router
protected_router.include_router(rag_router)
# Monitoring (detailed health and status stay behind login; the
# unauthenticated liveness check is GET /health on the app itself)
from .monitoring import router as monitoring_router
protected_router.include_router(monitoring_router)

from .guardrails import router as guardrails_router
protected_router.include_router(guardrails_router)

api_router.include_router(protected_router)

__all__ = ["api_router"]
