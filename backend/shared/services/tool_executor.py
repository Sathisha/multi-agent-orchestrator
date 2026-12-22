"""
Tool Executor Service for integrating tools with agent execution.

This service handles the execution of tools during agent runs, including:
- Looking up the tools an agent may use
- Running a tool call through the registry, behind the approval gate
"""


from typing import Dict, Any, Optional, List
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from ..services.tool_registry import ToolRegistryService
from ..services.rag_service import RAGService
from ..services.memory_manager import get_memory_manager
from ..logging.config import get_logger

from ..core.tracing import tool_span
from .agent_runtime import ToolApprovalRequired

logger = get_logger(__name__)


class ToolExecutorService:
    """Service for executing tools within agent workflows."""
    
    def __init__(self, session: AsyncSession, tool_gate=None,
                 run_context: Optional[Dict[str, Any]] = None):
        self.session = session
        self.tool_registry = ToolRegistryService(session)
        # ToolGate (tool_approval.py): decides whether a requires_approval
        # tool may run. Without one, such tools never run.
        self.tool_gate = tool_gate
        # Extra caller details for the tool audit record (execution id...).
        self.run_context = run_context or {}
    
    async def get_tools_info(self, tool_identifiers: List[str]) -> List[Dict[str, Any]]:
        """Registry records (id, name, description, input_schema, tool_type) for the given names or ids."""
        return await self._get_tools_info(tool_identifiers)

    async def execute_tool_by_name(
        self, tool_name: str, parameters: Dict[str, Any], user_id: str, agent_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Run one tool by registry name. Returns {"status", "output", "error"}."""
        return await self._execute_tool_by_name(tool_name, parameters, user_id, agent_id=agent_id)

    async def _get_tools_info(self, tool_identifiers: List[str]) -> List[Dict[str, Any]]:
        """Get tool information for the given identifiers."""
        tools_info = []
        
        for identifier in tool_identifiers:
            try:
                # Try as UUID first
                tool_id = UUID(identifier)
                tool = await self.tool_registry.get_tool(tool_id)
            except (ValueError, TypeError):
                # Otherwise search by name
                tools = await self.tool_registry.list_tools(limit=100)
                tool = next((t for t in tools if t.name == identifier), None)
            
            if tool:
                tools_info.append({
                    "id": str(tool.id),
                    "name": tool.name,
                    "description": tool.description,
                    "input_schema": tool.input_schema,
                    "tool_type": tool.tool_type
                })
        
        return tools_info
    
    async def _execute_tool_by_name(
        self,
        tool_name: str,
        parameters: Dict[str, Any],
        user_id: str,
        agent_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Execute a tool by name."""
        try:
            # Find tool by name
            tools = await self.tool_registry.list_tools(limit=100)
            tool = next((t for t in tools if t.name == tool_name), None)
            
            if not tool:
                # Check for system tools like knowledge_base that might not be in registry if manually added
                if tool_name == "knowledge_base":
                    with tool_span("knowledge_base", tool_type="datastore"):
                        return await self._execute_rag_search(parameters, user_id, agent_id)
                    
                return {
                    "status": "error",
                    "error": f"Tool {tool_name} not found"
                }
            
            async def run(extra_context: Dict[str, Any]) -> Dict[str, Any]:
                result = await self.tool_registry.execute_tool(
                    user_id=user_id,
                    tool_id=tool.id,
                    inputs=parameters,
                    context={
                        "source": "agent_execution", "agent_id": agent_id,
                        **self.run_context, **extra_context,
                    }
                )
                # Result is a dict, not a Pydantic model
                return {
                    "status": "success" if result.get("status") == "success" else "error",
                    "output": result.get("outputs"),
                    "error": result.get("error")
                }

            if getattr(tool, "requires_approval", False):
                if self.tool_gate is None:
                    # Fail closed: this caller can't pause for a person.
                    return {
                        "status": "error",
                        "error": f"Tool {tool_name} needs a person's approval and can't run here",
                    }
                return await self.tool_gate.run(tool, parameters, run)
            return await run({})

        except ToolApprovalRequired:
            raise
        except Exception as e:
            logger.error(f"Error executing tool {tool_name}: {e}", exc_info=True)
            return {
                "status": "error",
                "error": str(e)
            }
            
    async def _execute_rag_search(self, parameters: Dict[str, Any], user_id: str, agent_id: Optional[str] = None) -> Dict[str, Any]:
        """Execute RAG search."""
        try:
            query = parameters.get("query")
            limit = parameters.get("limit", 3)
            
            if not query:
                return {"status": "error", "error": "Query is required"}
                
            memory_manager = await get_memory_manager()
            rag_service = RAGService(self.session, memory_manager)
            
            # Parse user_id to UUID
            try:
                owner_id = UUID(user_id) if user_id else None
                if not owner_id:
                     # Attempt to generic search or fail?
                     return {"status": "error", "error": "User ID required for RAG"}
            except ValueError:
                # If user_id isn't a valid UUID, we can't query RAG
                return {"status": "error", "error": "Invalid User ID for RAG"}

            # Parse agent_id
            parsed_agent_id = None
            if agent_id:
                try:
                    parsed_agent_id = UUID(agent_id)
                except ValueError:
                    pass

            results = await rag_service.query(query, owner_id, limit, agent_id=parsed_agent_id)
            
            return {
                "status": "success",
                "output": {
                    "results": results,
                    "count": len(results),
                    "query": query
                }
            }
        except Exception as e:
            logger.error(f"RAG search error: {e}")
            return {"status": "error", "error": str(e)}
