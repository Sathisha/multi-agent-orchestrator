from datetime import datetime
from typing import List, Optional, Dict, Any
from uuid import UUID
import json
import logging
import re

from fastapi import APIRouter, Depends, HTTPException, Query, status, Request
from .dependencies import requires_permission
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field, field_validator

from ..database.connection import get_async_db
from ..services.agent import AgentService, AgentDeploymentService, AgentExecutionService, AgentMemoryService
from ..services.deletion import InUseError
from ..services.permission_service import PermissionService
from ..models.agent import Agent, AgentType, AgentStatus, AgentDeployment, AgentExecution, AgentMemory
from ..middleware.permissions import require_permission
from ..api.auth import get_current_user

router = APIRouter(prefix="/agents", tags=["agents"])

def _check_config(config: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Refuse an unusable structured-output schema when the agent is saved, not at run time."""
    from ..services.llm_providers.structured_output import OutputSchemaError, check_output_schema

    if config and config.get("output_schema"):
        try:
            check_output_schema(config["output_schema"])
        except OutputSchemaError as e:
            raise ValueError(str(e)) from e
    return config


# Pydantic models for API requests/responses
class AgentCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    type: AgentType = AgentType.CONVERSATIONAL
    # Defaults to draft. The create wizard sends the status picked in its form.
    status: Optional[AgentStatus] = None
    config: Dict[str, Any] = Field(default_factory=dict)
    system_prompt: Optional[str] = None
    llm_config: Optional[Dict[str, Any]] = None
    available_tools: Optional[List[str]] = None
    capabilities: Optional[List[str]] = None
    tags: Optional[List[str]] = None

    @field_validator("config")
    @classmethod
    def _check_config(cls, value):
        return _check_config(value)


class AgentUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    status: Optional[AgentStatus] = None
    config: Optional[Dict[str, Any]] = None
    system_prompt: Optional[str] = None
    llm_config: Optional[Dict[str, Any]] = None
    available_tools: Optional[List[str]] = None
    capabilities: Optional[List[str]] = None
    tags: Optional[List[str]] = None

    @field_validator("config")
    @classmethod
    def _check_config(cls, value):
        return _check_config(value)


class AgentResponse(BaseModel):
    id: UUID
    name: str
    description: Optional[str]
    type: str
    status: str
    version: str
    config: Dict[str, Any]
    system_prompt: Optional[str] = None
    llm_config: Optional[Dict[str, Any]] = Field(None, validation_alias="model_config_dict")
    available_tools: Optional[List[str]] = None
    capabilities: Optional[List[str]] = None
    tags: Optional[List[str]] = None
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class DeletedAgentResponse(BaseModel):
    id: UUID
    name: str
    description: Optional[str]
    type: str
    deleted_at: datetime = Field(validation_alias="updated_at")

    class Config:
        from_attributes = True


class RestoredAgentResponse(BaseModel):
    id: UUID
    name: str
    renamed_from: Optional[str] = Field(
        None, description="The agent's name before, when another agent has that name now"
    )


class AgentDeploymentRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    environment: str = Field(default="development")
    config: Optional[Dict[str, Any]] = None
    resource_limits: Optional[Dict[str, Any]] = None


class AgentDeploymentResponse(BaseModel):
    id: UUID
    agent_id: UUID
    name: str
    environment: str
    status: str
    config: Optional[Dict[str, Any]]
    resource_limits: Optional[Dict[str, Any]] = None
    deployed_at: Optional[datetime] = None
    created_at: datetime
    
    class Config:
        from_attributes = True


class AgentExecutionRequest(BaseModel):
    input_data: Dict[str, Any]
    deployment_id: Optional[UUID] = None
    session_id: Optional[str] = None


class AgentExecutionResponse(BaseModel):
    id: UUID
    agent_id: UUID
    deployment_id: Optional[UUID]
    session_id: Optional[str]
    input_data: Optional[Dict[str, Any]]
    output_data: Optional[Dict[str, Any]]
    status: str
    error_message: Optional[str]
    tokens_used: Optional[int]
    execution_time_ms: Optional[int] = None
    cost: Optional[float] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    
    class Config:
        from_attributes = True


class AgentMemoryRequest(BaseModel):
    content: str = Field(..., min_length=1)
    memory_type: str = Field(default="conversation")
    session_id: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None
    importance_score: Optional[float] = None


class AgentMemoryResponse(BaseModel):
    id: UUID
    agent_id: UUID
    session_id: Optional[str] = None
    memory_type: str
    content: str
    # The ORM attribute is memory_metadata (SQLAlchemy reserves "metadata").
    metadata: Optional[Dict[str, Any]] = Field(None, validation_alias="memory_metadata")
    importance_score: Optional[float] = None
    access_count: int = 0
    last_accessed_at: Optional[datetime] = None
    created_at: datetime

    class Config:
        from_attributes = True


class AgentMemoryListResponse(BaseModel):
    items: List[AgentMemoryResponse]
    total: int
    limit: int
    offset: int


class AgentMemoryClearResponse(BaseModel):
    deleted: int


class AgentStatisticsResponse(BaseModel):
    agent_id: UUID
    total_executions: int
    successful_executions: int
    failed_executions: int
    success_rate: float
    avg_execution_time_ms: float
    total_tokens_used: int
    total_cost: float
    total_memories: int
    total_memory_size_bytes: int


class PromptRefinementRequest(BaseModel):
    original_prompt: str = Field(..., min_length=1)
    agent_type: Optional[str] = None
    llm_model_id: Optional[UUID] = None


class PromptRefinementResponse(BaseModel):
    refined_prompt: str
    improvements: List[str]
    confidence: float = Field(..., ge=0.0, le=1.0)


# RBAC models
class AgentRoleAssignRequest(BaseModel):
    role_id: UUID
    access_type: str = Field(..., pattern="^(view|execute|modify)$")


class AgentRoleResponse(BaseModel):
    role_id: UUID
    role_name: str
    access_type: str


# Agent CRUD endpoints
def _check_model_routing(config: Optional[Dict[str, Any]]) -> None:
    """422 for an unusable fallback_model, max_total_tokens or max_cost_usd (see model_router.py)."""
    from ..services.model_router import ModelRoutingConfigError, check_routing_config

    try:
        check_routing_config(config)
    except ModelRoutingConfigError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))


@router.post("", response_model=AgentResponse, status_code=status.HTTP_201_CREATED)
@requires_permission("agent.create")
async def create_agent(
    request: AgentCreateRequest,
    session: AsyncSession = Depends(get_async_db),
    current_user = Depends(require_permission("agent.create"))
):
    """Create a new agent"""
    _check_model_routing(request.config)
    service = AgentService(session)
    
    try:
        agent = await service.create_agent(
            name=request.name,
            description=request.description,
            agent_type=request.type,
            status=request.status,
            config=request.config,
            system_prompt=request.system_prompt,
            llm_config=request.llm_config,
            available_tools=request.available_tools,
            capabilities=request.capabilities,
            tags=request.tags,
            created_by=str(current_user.id)
        )
        
        return agent
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("", response_model=List[AgentResponse])
async def list_agents(
    agent_type: Optional[AgentType] = None,
    status_filter: Optional[AgentStatus] = None,
    tags: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
    session: AsyncSession = Depends(get_async_db),
    current_user = Depends(require_permission("agent.view"))
):
    """List agents"""
    service = AgentService(session)
    
    # Parse tags if provided
    tag_list = tags.split(",") if tags else None
    
    agents = await service.list_agents(
        agent_type=agent_type,
        status=status_filter,
        tags=tag_list,
        limit=limit,
        offset=offset
    )
    
    return agents


@router.get("/deleted", response_model=List[DeletedAgentResponse])
async def list_deleted_agents(
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_async_db)
):
    """List deleted agents, last deleted first"""
    return await AgentService(session).list_deleted(limit=limit, offset=offset)


@router.get("/{agent_id}", response_model=AgentResponse)
async def get_agent(
    agent_id: UUID,
    session: AsyncSession = Depends(get_async_db),
    current_user = Depends(require_permission("agent.view"))
):
    """Get agent by ID"""
    service = AgentService(session)
    
    agent = await service.get_by_id(str(agent_id))
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    
    return agent


@router.put("/{agent_id}", response_model=AgentResponse)
async def update_agent(
    agent_id: UUID,
    request: AgentUpdateRequest,
    session: AsyncSession = Depends(get_async_db),
    current_user = Depends(require_permission("agent.manage"))
):
    """Update agent"""
    _check_model_routing(request.config)
    service = AgentService(session)
    
    agent = await service.update_agent(
        agent_id=str(agent_id),
        name=request.name,
        description=request.description,
        status=request.status,
        config=request.config,
        system_prompt=request.system_prompt,
        llm_config=request.llm_config,
        available_tools=request.available_tools,
        capabilities=request.capabilities,
        tags=request.tags,
        updated_by=str(current_user.id)
    )
    
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    
    return agent


@router.post("/{agent_id}/activate")
async def activate_agent(
    agent_id: UUID,
    session: AsyncSession = Depends(get_async_db),
    current_user: Dict[str, Any] = Depends(lambda: {"user_id": "00000000-0000-0000-0000-000000000000"})
):
    """Activate agent"""
    service = AgentService(session)
    
    agent = await service.activate_agent(str(agent_id), current_user["user_id"])
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    
    return {"message": "Agent activated successfully"}


@router.post("/{agent_id}/deactivate")
async def deactivate_agent(
    agent_id: UUID,
    session: AsyncSession = Depends(get_async_db),
    current_user: Dict[str, Any] = Depends(lambda: {"user_id": "00000000-0000-0000-0000-000000000000"})
):
    """Deactivate agent"""
    service = AgentService(session)
    
    agent = await service.deactivate_agent(str(agent_id), current_user["user_id"])
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    
    return {"message": "Agent deactivated successfully"}


@router.delete("/{agent_id}", responses={409: {"description": "Workflows use the agent"}})
async def delete_agent(
    agent_id: UUID,
    session: AsyncSession = Depends(get_async_db),
    current_user = Depends(require_permission("agent.manage"))
):
    """
    Delete agent

    It can no longer be opened or run until it is restored. Its past runs and its
    memories are kept.
    Answers 409, naming the workflows, while any workflow uses the agent.
    """
    service = AgentService(session)
    
    try:
        success = await service.delete(str(agent_id))
    except InUseError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    if not success:
        raise HTTPException(status_code=404, detail="Agent not found")
    
    return {"message": "Agent deleted successfully"}


@router.post("/{agent_id}/restore", response_model=RestoredAgentResponse)
async def restore_agent(
    agent_id: UUID,
    session: AsyncSession = Depends(get_async_db)
):
    """
    Restore a deleted agent

    It comes back with its configuration, status, roles, knowledge sources and
    memories. If another agent has its name now, "(restored)" is added to it.
    """
    restored = await AgentService(session).restore(str(agent_id))
    if restored is None:
        raise HTTPException(status_code=404, detail="Deleted agent not found")
    return RestoredAgentResponse(
        id=restored.agent.id, name=restored.agent.name, renamed_from=restored.renamed_from
    )


@router.get("/{agent_id}/statistics", response_model=AgentStatisticsResponse)
async def get_agent_statistics(
    agent_id: UUID,
    session: AsyncSession = Depends(get_async_db)
):
    """Get agent usage statistics"""
    service = AgentService(session)
    
    stats = await service.get_agent_statistics(str(agent_id))
    if not stats:
        raise HTTPException(status_code=404, detail="Agent not found")
    
    return AgentStatisticsResponse(**stats)


# Agent deployment endpoints
@router.post("/{agent_id}/deployments", response_model=AgentDeploymentResponse)
async def create_deployment(
    agent_id: UUID,
    request: AgentDeploymentRequest,
    session: AsyncSession = Depends(get_async_db),
    current_user: Dict[str, Any] = Depends(lambda: {"user_id": "00000000-0000-0000-0000-000000000000"})
):
    """Create agent deployment"""
    service = AgentDeploymentService(session)
    
    try:
        deployment = await service.create_deployment(
            agent_id=str(agent_id),
            name=request.name,
            environment=request.environment,
            config=request.config,
            resource_limits=request.resource_limits,
            created_by=current_user["user_id"]
        )
        return deployment
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{agent_id}/deployments", response_model=List[AgentDeploymentResponse])
async def list_deployments(
    agent_id: UUID,
    session: AsyncSession = Depends(get_async_db)
):
    """List agent deployments"""
    service = AgentDeploymentService(session)
    
    deployments = await service.list_by_agent(str(agent_id))
    return deployments


@router.post("/deployments/{deployment_id}/deploy")
async def deploy_agent(
    deployment_id: UUID,
    session: AsyncSession = Depends(get_async_db),
    current_user: Dict[str, Any] = Depends(lambda: {"user_id": "00000000-0000-0000-0000-000000000000"})
):
    """Deploy agent"""
    service = AgentDeploymentService(session)
    
    deployment = await service.deploy(str(deployment_id), current_user["user_id"])
    if not deployment:
        raise HTTPException(status_code=404, detail="Deployment not found")
    
    return {"message": "Agent deployed successfully"}


# Agent execution endpoints
@router.post("/{agent_id}/execute", response_model=AgentExecutionResponse)
@requires_permission("agent.execute")
async def execute_agent(
    agent_id: UUID,
    request: AgentExecutionRequest,
    session: AsyncSession = Depends(get_async_db),
    current_user = Depends(require_permission("agent.execute"))
):
    """Execute agent"""
    service = AgentExecutionService(session)
    
    try:
        execution = await service.create_execution(
            agent_id=str(agent_id),
            input_data=request.input_data,
            deployment_id=str(request.deployment_id) if request.deployment_id else None,
            session_id=request.session_id,
            created_by=str(current_user.id)
        )
        
        return execution
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{agent_id}/executions", response_model=List[AgentExecutionResponse])
async def list_executions(
    agent_id: UUID,
    session_id: Optional[str] = None,
    status_filter: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
    session: AsyncSession = Depends(get_async_db)
):
    """List agent executions"""
    service = AgentExecutionService(session)
    
    executions = await service.list_by_agent(
        str(agent_id),
        session_id=session_id,
        status=status_filter,
        limit=limit,
        offset=offset
    )
    
    return executions


# Agent memory endpoints
def _vector_store_error(e: Exception) -> HTTPException:
    logging.getLogger(__name__).error(f"Memory vector store error: {e}")
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="The memory vector store is unavailable; nothing was deleted",
    )


@router.post("/{agent_id}/memories", response_model=AgentMemoryResponse)
@requires_permission("agent.execute")
async def create_memory(
    agent_id: UUID,
    request: AgentMemoryRequest,
    session: AsyncSession = Depends(get_async_db),
    current_user = Depends(get_current_user)
):
    """Create agent memory"""
    service = AgentMemoryService(session)

    try:
        memory = await service.create_memory(
            agent_id=str(agent_id),
            content=request.content,
            memory_type=request.memory_type,
            session_id=request.session_id,
            metadata=request.metadata,
            importance_score=request.importance_score,
            created_by=current_user.id
        )
        return memory
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{agent_id}/memories", response_model=AgentMemoryListResponse)
async def list_memories(
    agent_id: UUID,
    session_id: Optional[str] = None,
    memory_type: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_async_db)
):
    """List an agent's memories, newest first"""
    service = AgentMemoryService(session)

    items = await service.get_agent_memories(
        agent_id=str(agent_id),
        session_id=session_id,
        memory_type=memory_type,
        limit=limit,
        offset=offset
    )
    total = await service.count_agent_memories(
        agent_id=str(agent_id), session_id=session_id, memory_type=memory_type
    )
    return AgentMemoryListResponse(
        items=[AgentMemoryResponse.model_validate(m) for m in items],
        total=total, limit=limit, offset=offset,
    )


@router.delete("/{agent_id}/memories", response_model=AgentMemoryClearResponse)
async def clear_memories(
    agent_id: UUID,
    session: AsyncSession = Depends(get_async_db)
):
    """Delete all of an agent's memories (database rows and vectors)"""
    service = AgentMemoryService(session)
    try:
        deleted = await service.clear_agent_memories(str(agent_id))
    except Exception as e:
        raise _vector_store_error(e)
    return AgentMemoryClearResponse(deleted=deleted)


@router.delete("/{agent_id}/memories/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_memory(
    agent_id: UUID,
    memory_id: UUID,
    session: AsyncSession = Depends(get_async_db)
):
    """Delete one of an agent's memories"""
    service = AgentMemoryService(session)
    try:
        found = await service.delete_memory(str(agent_id), str(memory_id))
    except Exception as e:
        raise _vector_store_error(e)
    if not found:
        raise HTTPException(status_code=404, detail="Memory not found")


@router.get("/memories/{memory_id}", response_model=AgentMemoryResponse)
async def get_memory(
    memory_id: UUID,
    session: AsyncSession = Depends(get_async_db)
):
    """Get and access a specific memory"""
    service = AgentMemoryService(session)

    memory = await service.access_memory(str(memory_id))
    if not memory:
        raise HTTPException(status_code=404, detail="Memory not found")

    return memory


logger = logging.getLogger(__name__)


@router.post("/refine-prompt", response_model=PromptRefinementResponse)
@requires_permission("agent.create")
async def refine_agent_prompt(
    request: PromptRefinementRequest,
    session: AsyncSession = Depends(get_async_db)
):
    """Refine an agent's system prompt using AI for better clarity and effectiveness."""
    from ..services.llm_service import LLMService
    from ..services.llm_model import LLMModelService
    from ..models.agent import AgentConfig, LLMProvider
    
    try:
        llm_service = LLMService()
        model_config = None
        credentials = {}
        
        # Get LLM model if specified
        if request.llm_model_id:
            model_service = LLMModelService(session)
            llm_model = await model_service.get_llm_model(str(request.llm_model_id))
            
            if llm_model:
                model_config = AgentConfig(
                    name="prompt_refiner",
                    model=llm_model.name,
                    temperature=0.3,
                    max_tokens=4000,
                    llm_provider=llm_model.provider
                )
                if llm_model.api_key:
                    credentials["api_key"] = llm_model.api_key
                if llm_model.api_base:
                    credentials["base_url"] = llm_model.api_base
        
        # Fallback config
        if not model_config:
            model_config = AgentConfig(
                name="prompt_refiner",
                model="llama3.2",
                temperature=0.3,
                max_tokens=4000,
                llm_provider=LLMProvider.OLLAMA
            )
        
        # Refinement prompt
        system_prompt = """You are an expert at crafting effective system prompts for AI agents.
Refine prompts to be clear, specific, well-structured, and follow best practices.

Output ONLY valid JSON in this format:
{
  "refined_prompt": "the improved prompt",
  "improvements": ["improvement 1", "improvement 2"],
  "confidence": 0.8
}"""
        
        user_msg = f"""Original prompt: "{request.original_prompt}"
Agent type: {request.agent_type or 'general'}

Please refine this prompt. Output only JSON."""
        
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_msg}
        ]
        
        response = await llm_service.generate_response(messages, model_config, credentials=credentials or None)
        content = response.content.strip()
        
        # Clean markdown code blocks
        if content.startswith("```"):
            content = re.sub(r'^```[a-z]*\n?', '', content, flags=re.MULTILINE)
            content = re.sub(r'\n?```$', '', content, flags=re.MULTILINE).strip()
        
        # Parse JSON
        try:
            result = json.loads(content)
        except json.JSONDecodeError:
            match = re.search(r'(\{.*\})', content, re.DOTALL)
            result = json.loads(match.group(1)) if match else {
                "refined_prompt": request.original_prompt,
                "improvements": ["Unable to parse LLM response"],
                "confidence": 0.5
            }
        
        return PromptRefinementResponse(
            refined_prompt=result.get("refined_prompt", request.original_prompt),
            improvements=result.get("improvements", []),
            confidence=min(max(result.get("confidence", 0.7), 0.0), 1.0)
        )
        
    except Exception as e:
        logger.error(f"Prompt refinement failed: {e}", exc_info=True)
        # Return original prompt on error
        return PromptRefinementResponse(
            refined_prompt=request.original_prompt,
            improvements=[f"Refinement failed: {str(e)}"],
            confidence=0.0
        )


# ============================================================================
# Agent Role Management Endpoints (RBAC)
# ============================================================================

@router.post("/{agent_id}/roles", response_model=AgentRoleResponse, status_code=status.HTTP_201_CREATED)
async def assign_role_to_agent(
    agent_id: UUID,
    request: AgentRoleAssignRequest,
    session: AsyncSession = Depends(get_async_db),
    current_user = Depends(get_current_user)
):
    """
    Assign a role to an agent with specific access type.
    
    Only service users and super admins can assign roles to agents.
    """
    # Check permission
    permission_service = PermissionService(session)
    has_perm = await permission_service.has_permission(
        user=current_user,
        resource_type="agent",
        action="modify",
        resource_id=agent_id
    )
    
    if not has_perm:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions to assign roles to this agent"
        )
    
    try:
        # Assign role to agent
        assignment = await permission_service.assign_resource_role(
            resource_type="agent",
            resource_id=agent_id,
            role_id=request.role_id,
            access_type=request.access_type,
            created_by=current_user.id
        )
        
        # Get role name for response
        from ..services.rbac import RBACService
        rbac_service = RBACService(session)
        role = await rbac_service.get_role_by_id(request.role_id)
        
        return AgentRoleResponse(
            role_id=request.role_id,
            role_name=role.name if role else "unknown",
            access_type=request.access_type
        )
    except Exception as e:
        logger.error(f"Error assigning role to agent: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to assign role: {str(e)}"
        )


@router.get("/{agent_id}/roles", response_model=List[AgentRoleResponse])
async def list_agent_roles(
    agent_id: UUID,
    session: AsyncSession = Depends(get_async_db),
    current_user = Depends(get_current_user)
):
    """Get all roles assigned to an agent."""
    permission_service = PermissionService(session)
    
    try:
        roles = await permission_service.get_resource_roles(
            resource_type="agent",
            resource_id=agent_id
        )
        
        return [
            AgentRoleResponse(
                role_id=role["role_id"],
                role_name=role["role_name"],
                access_type=role["access_type"]
            )
            for role in roles
        ]
    except Exception as e:
        logger.error(f"Error listing agent roles: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to list agent roles: {str(e)}"
        )


@router.delete("/{agent_id}/roles/{role_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_role_from_agent(
    agent_id: UUID,
    role_id: UUID,
    session: AsyncSession = Depends(get_async_db),
    current_user = Depends(get_current_user)
):
    """Remove a role from an agent."""
    # Check permission
    permission_service = PermissionService(session)
    has_perm = await permission_service.has_permission(
        user=current_user,
        resource_type="agent",
        action="modify",
        resource_id=agent_id
    )
    
    if not has_perm:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions to modify agent roles"
        )
    
    try:
        success = await permission_service.revoke_resource_role(
            resource_type="agent",
            resource_id=agent_id,
            role_id=role_id
        )
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Role assignment not found"
            )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error removing role from agent: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to remove role: {str(e)}"
        )
