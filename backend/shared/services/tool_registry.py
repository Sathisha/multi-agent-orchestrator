"""
Tool Registry Service for the AI Agent Framework.

This service manages custom tools and their lifecycle including validation,
registration, and execution.
"""

import asyncio
import json
import logging
import time
from datetime import datetime
from typing import Dict, List, Optional, Any, Tuple
from uuid import UUID, uuid4

from sqlalchemy import select, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..database import get_database_session
from ..models.tool import Tool, ToolType, ToolStatus, ToolRequest, ToolResponse, ToolUpdateRequest
from ..models.audit import AuditLog, AuditEventType, AuditOutcome, AuditSeverity
from ..services.base import BaseService
from ..services.validation import ValidationService
from .custom_tool_sandbox import (
    CustomToolRunError,
    CustomToolsDisabledError,
    EXIT_ERROR,
    EXIT_INTERRUPTED,
    EXIT_REFUSED,
    EXIT_SUCCESS,
    code_hash,
    ensure_execution_allowed,
    is_trusted_code,
    execute_tool_code,
    redact_secrets,
    redact_secrets_in,
    resolve_timeout,
    tool_allowed_hosts,
    tool_needs_network,
)
# from ..services.rbac import RBACService # RBAC Disabled for single-tenant simplified
from ..logging.config import get_logger
from ..core.tracing import tool_span

logger = get_logger(__name__)

# A shutdown waits 5 seconds for its runs to stop (run_recovery.release_all).
INTERRUPTED_RECORD_SECONDS = 3


class ToolValidationError(Exception):
    """Exception raised when tool validation fails."""
    pass


class ToolExecutionError(Exception):
    """Exception raised when tool execution fails."""

    def __init__(self, message: str = "", exit_reason: str = EXIT_ERROR):
        super().__init__(message)
        self.exit_reason = exit_reason


# Context keys copied into the audit record to say who called a tool. Inputs,
# outputs and the rest of the context are never recorded.
_AUDIT_CONTEXT_KEYS = (
    "source", "agent_id", "execution_id", "chain_id", "chain_execution_id", "session_id",
    "approval_id", "approved_by",
)
_AUDIT_ERROR_CHARS = 2000


class ToolRegistryService(BaseService):
    """Service for managing custom tools and tool registry."""
    
    def __init__(self, session: Optional[AsyncSession] = None):
        super().__init__(session, Tool)
        self.validation_service = ValidationService()
        self._execution_cache = {}
        self._validation_cache = {}
    
    async def create_tool(
        self,
        user_id: str,
        tool_request: ToolRequest
    ) -> ToolResponse:
        """Create a new custom tool."""
        
        async with get_database_session() as session:
            # Check if tool name already exists
            existing_tool = await session.execute(
                select(Tool).where(Tool.name == tool_request.name)
            )
            if existing_tool.scalar_one_or_none():
                raise ValueError(f"Tool with name '{tool_request.name}' already exists")
            
            # Create tool instance
            tool = Tool(
                id=uuid4(),
                created_by=UUID(user_id) if user_id else None,
                updated_by=UUID(user_id) if user_id else None,
                **tool_request.model_dump(exclude={"secrets"})
            )
            tool.apply_secret_changes(tool_request.secrets)
            
            # Validate tool if code is provided
            if tool.code:
                validation_result = await self._validate_tool_code(tool)
                if not validation_result.is_valid:
                    tool.status = ToolStatus.ERROR
                    tool.validation_errors = validation_result.errors
                else:
                    tool.status = ToolStatus.DRAFT
                    tool.last_validated_at = datetime.utcnow()
            
            session.add(tool)
            await session.commit()
            await session.refresh(tool)
            
            logger.info(
                "Tool created successfully",
                tool_id=str(tool.id),
                tool_name=tool.name,
                user_id=str(user_id)
            )
            
            return ToolResponse.model_validate(tool)
    
    async def get_tool(
        self,
        tool_id: UUID
    ) -> Optional[ToolResponse]:
        """Get a tool by ID."""
        
        async with get_database_session() as session:
            result = await session.execute(
                select(Tool).where(Tool.id == tool_id)
            )
            tool = result.scalar_one_or_none()
            
            if not tool:
                return None
            
            return ToolResponse.model_validate(tool)
    
    async def list_tools(
        self,
        tool_type: Optional[ToolType] = None,
        status: Optional[ToolStatus] = None,
        category: Optional[str] = None,
        tags: Optional[List[str]] = None,
        limit: int = 100,
        offset: int = 0,
        mcp_server_id: Optional[UUID] = None,
    ) -> List[ToolResponse]:
        """List tools with optional filtering."""
        
        async with get_database_session() as session:
            query = select(Tool)
            
            # Apply filters
            if tool_type:
                query = query.where(Tool.tool_type == tool_type)
            if status:
                query = query.where(Tool.status == status)
            if category:
                query = query.where(Tool.category == category)
            if tags:
                for tag in tags:
                    query = query.where(Tool.tags.contains([tag]))
            if mcp_server_id:
                query = query.where(Tool.mcp_server_id == mcp_server_id)
            
            # Apply pagination
            query = query.offset(offset).limit(limit).order_by(Tool.created_at.desc())
            
            result = await session.execute(query)
            tools = result.scalars().all()
            
            return [ToolResponse.model_validate(tool) for tool in tools]
    
    async def update_tool(
        self,
        user_id: str,
        tool_id: UUID,
        tool_request: ToolRequest | ToolUpdateRequest
    ) -> ToolResponse:
        """Update an existing tool. Only the fields set in the request change."""
        
        async with get_database_session() as session:
            # Get existing tool
            result = await session.execute(select(Tool).where(Tool.id == tool_id))
            tool = result.scalar_one_or_none()
            
            if not tool:
                raise ValueError(f"Tool with ID {tool_id} not found")
            
            # Update tool fields
            update_data = tool_request.model_dump(exclude_unset=True, exclude={"secrets"})
            for field, value in update_data.items():
                if hasattr(tool, field):
                    setattr(tool, field, value)
            tool.apply_secret_changes(tool_request.secrets)
            if tool.network_access and not tool.allowed_hosts:
                raise ToolValidationError(
                    "allowed_hosts must list the hosts this tool may reach when "
                    "network_access is true (use [\"*\"] for any public host)"
                )
            
            tool.updated_by = UUID(user_id) if user_id else None
            tool.updated_at = datetime.utcnow()
            
            # Re-validate if code changed
            if 'code' in update_data and tool.code:
                validation_result = await self._validate_tool_code(tool)
                if not validation_result.is_valid:
                    tool.status = ToolStatus.ERROR
                    tool.validation_errors = validation_result.errors
                else:
                    tool.status = ToolStatus.DRAFT
                    tool.last_validated_at = datetime.utcnow()
                    tool.validation_errors = []
            
            await session.commit()
            await session.refresh(tool)
            
            return ToolResponse.model_validate(tool)
    
    async def delete_tool(
        self,
        tool_id: UUID
    ) -> bool:
        """Delete a tool."""
        
        async with get_database_session() as session:
            result = await session.execute(select(Tool).where(Tool.id == tool_id))
            tool = result.scalar_one_or_none()
            
            if not tool:
                return False
            
            await session.delete(tool)
            await session.commit()
            
            return True
    
    async def validate_tool(
        self,
        tool_id: UUID
    ) -> Dict[str, Any]:
        """Validate a tool's code and configuration."""
        
        async with get_database_session() as session:
            result = await session.execute(select(Tool).where(Tool.id == tool_id))
            tool = result.scalar_one_or_none()
            
            if not tool:
                raise ValueError(f"Tool with ID {tool_id} not found")
            
            validation_result = await self._validate_tool_code(tool)
            
            tool.last_validated_at = datetime.utcnow()
            tool.validation_errors = validation_result.errors
            
            if validation_result.is_valid:
                if tool.status == ToolStatus.ERROR:
                    tool.status = ToolStatus.DRAFT
            else:
                tool.status = ToolStatus.ERROR
            
            await session.commit()
            
            return {
                "tool_id": str(tool_id),
                "is_valid": validation_result.is_valid,
                "errors": validation_result.errors,
                "validated_at": tool.last_validated_at.isoformat()
            }
    
    async def execute_tool(
        self,
        user_id: str,
        tool_id: UUID,
        inputs: Dict[str, Any],
        context: Optional[Dict[str, Any]] = None,
        timeout_override: Optional[int] = None
    ) -> Dict[str, Any]:
        """Execute a tool with given inputs."""
        
        async with get_database_session() as session:
            result = await session.execute(select(Tool).where(Tool.id == tool_id))
            tool = result.scalar_one_or_none()
            
            if not tool:
                raise ValueError(f"Tool with ID {tool_id} not found")
            
            # Allow executing drafts for testing?
            # if tool.status != ToolStatus.ACTIVE:
            #     raise ToolExecutionError(f"Tool is not active (status: {tool.status})")
            
            execution_id = str(uuid4())
            start_time = time.time()
            run_report: Dict[str, Any] = {}
            
            try:
                with tool_span(tool.name, tool.id, getattr(tool.tool_type, "value", tool.tool_type)):
                    if tool.input_schema:
                        self.validation_service.validate_json_schema(inputs, tool.input_schema)

                    if tool.tool_type == ToolType.CUSTOM:
                        outputs = await self._execute_custom_tool(
                            tool, inputs, context, timeout_override, run_report
                        )
                    elif tool.tool_type == ToolType.MCP_SERVER:
                        outputs = await self._execute_mcp_tool(session, tool, inputs)
                    else:
                        raise ToolExecutionError(f"Unsupported tool type: {tool.tool_type}")
                
                execution_time = int((time.time() - start_time) * 1000)
                
                tool.usage_count += 1
                tool.last_used_at = datetime.utcnow()
                
                if tool.average_execution_time:
                    tool.average_execution_time = int((tool.average_execution_time + execution_time) / 2)
                else:
                    tool.average_execution_time = execution_time
                
                run_report.setdefault("exit_reason", EXIT_SUCCESS)
                response = {
                    "tool_id": str(tool_id),
                    "execution_id": execution_id,
                    "status": "success",
                    "outputs": outputs,
                    "execution_time": execution_time,
                    "started_at": datetime.fromtimestamp(start_time).isoformat(),
                    "completed_at": datetime.utcnow().isoformat()
                }
                error = None
                
            except asyncio.CancelledError:
                # The run was stopped or timed out, or the backend is shutting down. The call
                # may have taken effect, so it is recorded like any other.
                run_report["exit_reason"] = EXIT_INTERRUPTED
                await self._record_interrupted_call(tool_audit_record(
                    tool, user_id, context, execution_id, int((time.time() - start_time) * 1000), run_report,
                    "The call was cut off before it ended; it may or may not have taken effect",
                ))
                raise
            except Exception as e:
                execution_time = int((time.time() - start_time) * 1000)
                run_report.setdefault(
                    "exit_reason", getattr(e, "exit_reason", None) or EXIT_ERROR
                )
                error = str(e)
                response = {
                    "tool_id": str(tool_id),
                    "execution_id": execution_id,
                    "status": "error",
                    "error": error,
                    "execution_time": execution_time,
                    "started_at": datetime.fromtimestamp(start_time).isoformat(),
                    "completed_at": datetime.utcnow().isoformat()
                }

            session.add(tool_audit_record(
                tool, user_id, context, execution_id, execution_time, run_report, error
            ))
            try:
                await session.commit()
            except Exception:
                # The tool already ran; say loudly that its record is missing.
                # The tool runner keeps its own log line per call as well.
                logger.exception(
                    f"Could not write the audit record for tool {tool.id} "
                    f"(execution {execution_id})"
                )
                await session.rollback()
            return response

    @staticmethod
    async def _record_interrupted_call(record: AuditLog) -> None:
        """Save the audit record of a call that was cut off, without holding up its cancellation for long."""
        try:
            async with asyncio.timeout(INTERRUPTED_RECORD_SECONDS):
                # Its own session: the call's may have been cut off in the middle of a query.
                async with get_database_session() as session:
                    session.add(record)
                    await session.commit()
        except Exception:
            logger.exception(f"Could not write the audit record of an interrupted tool call: {record.message}")
    
    async def get_tool_templates(self) -> List[Dict[str, Any]]:
        """Get available tool templates for development."""
        return [
            {
                "name": "weather_template",
                "display_name": "Weather Checker Template",
                "description": "API-based weather lookup template using Open-Meteo",
                "code": "def execute(inputs, context=None):\n    import httpx\n    location = inputs.get('location', 'London')\n    geo_url = f\"https://geocoding-api.open-meteo.com/v1/search?name={location}&count=1&language=en&format=json\"\n    with httpx.Client(timeout=10.0) as client:\n        geo_res = client.get(geo_url)\n        if geo_res.status_code != 200 or not geo_res.json().get('results'):\n            return {\"error\": f\"Could not find location: {location}\"}\n        res = geo_res.json()['results'][0]\n        lat, lon = res['latitude'], res['longitude']\n        w_url = f\"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&current_weather=true\"\n        w_res = client.get(w_url)\n        if w_res.status_code != 200: return {\"error\": \"Weather service unavailable\"}\n        w_data = w_res.json()['current_weather']\n        return {\n            \"location\": res['name'],\n            \"temperature\": w_data['temperature'],\n            \"condition_code\": w_data['weathercode']\n        }",
                "input_schema": {
                    "type": "object",
                    "properties": {"location": {"type": "string"}},
                    "required": ["location"]
                }
            },
            {
                "name": "wikipedia_template",
                "display_name": "Wikipedia Search Template",
                "description": "API-based Wikipedia lookup template",
                "code": "def execute(inputs, context=None):\n    import httpx\n    query = inputs.get('query')\n    url = f\"https://en.wikipedia.org/api/rest_v1/page/summary/{query.replace(' ', '_')}\"\n    with httpx.Client(timeout=10.0) as client:\n        res = client.get(url)\n        if res.status_code != 200: return {\"error\": \"Wikipedia service error\"}\n        data = res.json()\n        return {\n            \"title\": data.get('title'),\n            \"summary\": data.get('extract')\n        }",
                "input_schema": {
                    "type": "object",
                    "properties": {"query": {"type": "string"}},
                    "required": ["query"]
                }
            }
        ]
    
    async def discover_tools(
        self,
        include_mcp: bool = True
    ) -> Dict[str, Any]:
        """Discover available tools and capabilities."""
        
        async with get_database_session() as session:
            tools_query = select(Tool).where(Tool.status == ToolStatus.ACTIVE)
            
            if not include_mcp:
                tools_query = tools_query.where(Tool.tool_type != ToolType.MCP_SERVER)
            
            result = await session.execute(tools_query)
            tools = result.scalars().all()
            
            categories = set()
            capabilities = set()
            
            for tool in tools:
                if tool.category:
                    categories.add(tool.category)
                if tool.capabilities:
                    capabilities.update(tool.capabilities)
            
            return {
                "available_tools": [ToolResponse.model_validate(tool) for tool in tools],
                "categories": sorted(list(categories)),
                "capabilities": sorted(list(capabilities)),
                "total_count": len(tools)
            }

    async def _validate_tool_code(self, tool: Tool) -> 'ValidationResult':
        if not tool.code:
            return ValidationResult(is_valid=False, errors=["Tool code is required"])
        
        errors = []
        try:
            compile(tool.code, f"<tool_{tool.name}>", "exec")
            if "def execute(" not in tool.code:
                errors.append("Tool must define an 'execute' function")
        except SyntaxError as e:
            errors.append(f"Syntax error: {str(e)}")
        except Exception as e:
            errors.append(f"Validation error: {str(e)}")
        
        return ValidationResult(is_valid=len(errors) == 0, errors=errors)

    async def _execute_custom_tool(
        self, tool, inputs, context, timeout_override, report: Optional[Dict[str, Any]] = None
    ):
        report = {} if report is None else report
        if not tool.code:
            raise ToolExecutionError("Tool has no code", EXIT_REFUSED)

        # User-supplied code is refused unless the operator opted in; code that
        # ships with the repo (built-in and sample tools) always runs. Where it
        # runs (tool-runner sandbox or local process) is TOOL_SANDBOX_BACKEND.
        try:
            ensure_execution_allowed(tool.code, tool.name)
        except CustomToolsDisabledError as e:
            logger.warning(f"Blocked custom tool execution: {tool.name} ({tool.id})")
            raise ToolExecutionError(str(e), EXIT_REFUSED) from e

        timeout = resolve_timeout(timeout_override, getattr(tool, "timeout_seconds", None))
        # The tool's own secrets, for this call only. Replaces anything the
        # caller put under "secrets", so a caller cannot inject or read them.
        secrets = tool.decrypted_secrets() if hasattr(tool, "decrypted_secrets") else {}
        context = {**(context or {}), "secrets": secrets}
        metadata = getattr(tool, "tool_config_metadata", None)
        network = tool_needs_network(tool.code, metadata)
        allowed_hosts = tool_allowed_hosts(tool.code, metadata) if network else []
        report.update(timeout=timeout, network=network, allowed_hosts=allowed_hosts)
        try:
            result = await execute_tool_code(
                tool.code,
                inputs,
                context,
                timeout=timeout,
                entry_point=getattr(tool, "entry_point", None) or "execute",
                network=network,
                allowed_hosts=allowed_hosts,
                report=report,
            )
        except CustomToolRunError as e:
            raise ToolExecutionError(redact_secrets(str(e), secrets), e.reason) from e
        return redact_secrets_in(result, secrets)

    async def _execute_mcp_tool(self, session: AsyncSession, tool: Tool, inputs: Dict[str, Any]) -> Dict[str, Any]:
        """Call the tool on its MCP server. Server errors (isError) raise."""
        from .mcp_gateway import call_mcp_tool

        return await call_mcp_tool(session, tool, inputs)

class ValidationResult:
    def __init__(self, is_valid: bool, errors: List[str]):
        self.is_valid = is_valid
        self.errors = errors


def tool_audit_record(
    tool,
    user_id: Optional[str],
    context: Optional[Dict[str, Any]],
    execution_id: str,
    duration_ms: int,
    report: Dict[str, Any],
    error: Optional[str],
) -> AuditLog:
    """One audit_logs row (event tool_executed) for a tool run.

    Records which code ran (tool id and SHA-256 of the code), who asked, how
    long it took, why it ended and every connection the egress proxy allowed
    or refused. Never records inputs, outputs or secrets; ``error`` has
    already been through ``redact_secrets``.
    """
    code = getattr(tool, "code", None)
    exit_reason = report.get("exit_reason") or (EXIT_ERROR if error else EXIT_SUCCESS)
    egress = report.get("egress") or []
    blocked = [f"{e.get('host')}:{e.get('port')}" for e in egress if not e.get("allowed")]
    caller = {"user_id": str(user_id) if user_id else None}
    for key in _AUDIT_CONTEXT_KEYS:
        value = (context or {}).get(key)
        if value is not None:
            caller[key] = str(value)[:100]

    if blocked or exit_reason == EXIT_REFUSED:
        severity = AuditSeverity.HIGH
    elif error:
        severity = AuditSeverity.MEDIUM
    else:
        severity = AuditSeverity.LOW

    details = {
        "tool_id": str(tool.id),
        "tool_name": tool.name,
        "tool_type": getattr(tool.tool_type, "value", str(tool.tool_type)),
        "code_sha256": code_hash(code) if code else None,
        "trusted_code": is_trusted_code(code) if code else None,
        "caller": caller,
        "backend": report.get("backend"),
        "call_id": report.get("call_id"),
        "exit_reason": exit_reason,
        "duration_ms": duration_ms,
        "sandbox_duration_ms": report.get("sandbox_duration_ms"),
        "timeout_seconds": report.get("timeout"),
        "network": report.get("network", False),
        "allowed_hosts": report.get("allowed_hosts", []),
        "egress": egress,
        "blocked_egress": blocked,
    }
    message = f"Tool {tool.name}: {exit_reason}"
    if blocked:
        message += f", blocked egress to {', '.join(blocked[:5])}"

    user_uuid = None
    if user_id:
        try:
            user_uuid = UUID(str(user_id))
        except ValueError:
            user_uuid = None

    return AuditLog(
        event_type=AuditEventType.TOOL_EXECUTED.value,
        event_id=execution_id,
        correlation_id=report.get("call_id") or execution_id,
        user_id=user_uuid,
        source_service="tool_registry",
        resource_type="tool",
        resource_id=str(tool.id),
        resource_name=tool.name,
        action="execute",
        outcome=(AuditOutcome.FAILURE if error else AuditOutcome.SUCCESS).value,
        severity=severity.value,
        message=message,
        details=details,
        error_code=None if exit_reason == EXIT_SUCCESS else exit_reason,
        error_message=error[:_AUDIT_ERROR_CHARS] if error else None,
        compliance_tags=["tool_sandbox"],
    )
