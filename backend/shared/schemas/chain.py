"""Pydantic schemas for Chain Orchestration API."""

from typing import Optional, List, Dict, Any, Tuple
from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, Field, ConfigDict, model_validator

from shared.models.chain import ChainStatus, ChainNodeType, ChainExecutionStatus

# Budget of a whole workflow run. The upper limit is the one agents have (model_router.py).
_COST_BUDGET = dict(
    gt=0, le=10_000, allow_inf_nan=False,
    description="Cost budget in USD for one run of the whole workflow; null means no budget",
)


# ============================================================================
# Node Schemas
# ============================================================================

class ChainNodeSchema(BaseModel):
    """Schema for a chain node."""
    node_id: str = Field(..., description="Unique identifier within the chain")
    node_type: ChainNodeType = Field(..., description="Type of node")
    agent_id: Optional[UUID] = Field(None, description="Agent ID if node type is AGENT")
    label: str = Field(..., description="Display label for the node")
    position_x: float = Field(0.0, description="X position on canvas")
    position_y: float = Field(0.0, description="Y position on canvas")
    config: Dict[str, Any] = Field(default_factory=dict, description="Node-specific configuration")
    order_index: int = Field(0, description="Execution order hint")

    model_config = ConfigDict(from_attributes=True)


class ChainNodeResponse(ChainNodeSchema):
    """Response schema for a chain node with database fields."""
    id: UUID
    chain_id: UUID
    created_at: datetime
    updated_at: datetime


# ============================================================================
# Edge Schemas
# ============================================================================

class ChainEdgeSchema(BaseModel):
    """Schema for a chain edge (connection between nodes)."""
    edge_id: str = Field(..., description="Unique identifier within the chain")
    source_node_id: str = Field(..., description="Source node ID")
    target_node_id: str = Field(..., description="Target node ID")
    condition: Optional[Dict[str, Any]] = Field(None, description="Conditional routing logic")
    label: Optional[str] = Field(None, description="Display label for the edge")

    model_config = ConfigDict(from_attributes=True)


class ChainEdgeResponse(ChainEdgeSchema):
    """Response schema for a chain edge with database fields."""
    id: UUID
    chain_id: UUID
    created_at: datetime
    updated_at: datetime


# ============================================================================
# Chain Schemas
# ============================================================================

class ChainCreateRequest(BaseModel):
    """Request schema for creating a new chain."""
    name: str = Field(..., min_length=1, max_length=255, description="Chain name")
    description: Optional[str] = Field(None, description="Chain description")
    category: Optional[str] = Field(None, description="Chain category")
    tags: List[str] = Field(default_factory=list, description="Tags for categorization")
    nodes: List[ChainNodeSchema] = Field(default_factory=list, description="Chain nodes")
    edges: List[ChainEdgeSchema] = Field(default_factory=list, description="Chain edges")
    input_schema: Optional[Dict[str, Any]] = Field(None, description="JSON schema for inputs")
    output_schema: Optional[Dict[str, Any]] = Field(None, description="JSON schema for outputs")
    status: ChainStatus = Field(ChainStatus.DRAFT, description="Chain status")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")
    max_cost_usd: Optional[float] = Field(None, **_COST_BUDGET)


class ChainUpdateRequest(BaseModel):
    """Request schema for updating a chain."""
    name: Optional[str] = Field(None, min_length=1, max_length=255, description="Chain name")
    description: Optional[str] = Field(None, description="Chain description")
    category: Optional[str] = Field(None, description="Chain category")
    tags: Optional[List[str]] = Field(None, description="Tags for categorization")
    nodes: Optional[List[ChainNodeSchema]] = Field(None, description="Chain nodes")
    edges: Optional[List[ChainEdgeSchema]] = Field(None, description="Chain edges")
    input_schema: Optional[Dict[str, Any]] = Field(None, description="JSON schema for inputs")
    output_schema: Optional[Dict[str, Any]] = Field(None, description="JSON schema for outputs")
    status: Optional[ChainStatus] = Field(None, description="Chain status")
    metadata: Optional[Dict[str, Any]] = Field(None, description="Additional metadata")
    max_cost_usd: Optional[float] = Field(None, **_COST_BUDGET)


class ChainResponse(BaseModel):
    """Response schema for a chain."""
    id: UUID
    name: str
    description: Optional[str]
    status: str
    version: str
    category: Optional[str]
    tags: List[str]
    nodes: List[ChainNodeResponse]
    edges: List[ChainEdgeResponse]
    input_schema: Optional[Dict[str, Any]]
    output_schema: Optional[Dict[str, Any]]
    execution_count: int
    last_executed_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime
    metadata: Dict[str, Any] = Field(default_factory=dict, alias="chain_metadata")
    max_cost_usd: Optional[float] = Field(None, description="Cost budget in USD for one run of the whole workflow")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class ChainListResponse(BaseModel):
    """Response schema for listing chains (lighter version)."""
    id: UUID
    name: str
    description: Optional[str]
    status: str
    version: str
    category: Optional[str]
    tags: List[str]
    node_count: int = Field(0, description="Number of nodes in the chain")
    execution_count: int
    last_executed_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DeletedAgentRef(BaseModel):
    """A deleted agent that a deleted workflow uses."""
    id: UUID
    name: str

    model_config = ConfigDict(from_attributes=True)


class DeletedChainResponse(BaseModel):
    """A deleted workflow."""
    id: UUID
    name: str
    description: Optional[str]
    execution_count: int
    last_executed_at: Optional[datetime]
    deleted_at: datetime
    deleted_agents: List[DeletedAgentRef] = Field(
        description="Agents it uses that are deleted too, and have to be restored with it"
    )


class DeletedChainDetailResponse(DeletedChainResponse):
    """A deleted workflow with its steps, to read its past runs."""
    nodes: List[ChainNodeResponse]


class ChainRestoreRequest(BaseModel):
    """Request schema for restoring a deleted workflow."""
    restore_agents: bool = Field(
        False, description="Also restore the deleted agents it uses; needs agent.manage"
    )


class ChainRestoredAgent(BaseModel):
    """An agent that was restored with its workflow."""
    id: UUID
    name: str
    renamed_from: Optional[str] = Field(
        None, description="The agent's name before, when another agent has that name now"
    )


class ChainRestoreResponse(BaseModel):
    """Response schema for a restored workflow."""
    id: UUID
    name: str
    restored_agents: List[ChainRestoredAgent]


# ============================================================================
# Execution Schemas
# ============================================================================

class ChainExecuteRequest(BaseModel):
    """Request schema for executing a chain."""
    input_data: Dict[str, Any] = Field(..., description="Input data for the chain")
    execution_name: Optional[str] = Field(None, description="Name for this execution")
    variables: Optional[Dict[str, Any]] = Field(None, description="Initial variables")
    correlation_id: Optional[str] = Field(None, description="Correlation ID for tracking")
    model_override: Optional[Dict[str, Any]] = Field(
        None,
        description="Model for all agents of this run: llm_provider, model_name, fallback_model, temperature, "
                    "max_tokens. Other keys, such as budgets, are refused",
    )


def chain_run_usage(node_results: Optional[Dict[str, Any]]) -> Tuple[Optional[int], Optional[float]]:
    """Tokens and cost of a workflow run.

    The run's own total (``__spend__``) covers every model call, also those of
    failed and paused steps. Runs without one are summed over their agent nodes'
    recorded usage. Cost is None when any model had no known price.
    """
    spend = (node_results or {}).get("__spend__")
    if isinstance(spend, dict):
        return int(spend.get("tokens_used") or 0), spend.get("cost")
    usages = [
        entry["usage"] for key, entry in (node_results or {}).items()
        if not key.startswith("__") and isinstance(entry, dict) and isinstance(entry.get("usage"), dict)
    ]
    if not usages:
        return None, None
    tokens = sum(int(u.get("tokens_used") or 0) for u in usages)
    costs = [u.get("cost") for u in usages]
    cost = None if any(c is None for c in costs) else float(sum(costs))
    return tokens, cost


class _RunUsageFields(BaseModel):
    """Adds a workflow run's total tokens and cost, worked out from node_results."""
    tokens_used: Optional[int] = Field(None, description="Tokens used by the run's agent nodes")
    cost: Optional[float] = Field(None, description="Cost of the run's agent nodes (USD); null if any model has no known price")

    @model_validator(mode="before")
    @classmethod
    def _add_usage(cls, data: Any) -> Any:
        if isinstance(data, dict):
            tokens, cost = chain_run_usage(data.get("node_results"))
            return {"tokens_used": tokens, "cost": cost, **data}
        tokens, cost = chain_run_usage(getattr(data, "node_results", None))
        values = {name: getattr(data, name) for name in cls.model_fields if hasattr(data, name)}
        return {**values, "tokens_used": tokens, "cost": cost}


class ChainExecutionResponse(_RunUsageFields):
    """Response schema for chain execution."""
    id: UUID
    chain_id: UUID
    execution_name: Optional[str]
    status: str
    input_data: Dict[str, Any]
    output_data: Optional[Dict[str, Any]]
    variables: Dict[str, Any]
    node_results: Dict[str, Any]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    duration_seconds: Optional[int]
    current_node_id: Optional[str]
    completed_nodes: List[str]
    active_edges: List[str] = Field(default_factory=list)
    edge_results: Optional[Dict[str, Any]] = None
    error_message: Optional[str]
    error_details: Optional[Dict[str, Any]]
    correlation_id: Optional[str]
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ChainExecutionListResponse(_RunUsageFields):
    """Response schema for listing executions (lighter version)."""
    id: UUID
    chain_id: UUID
    execution_name: Optional[str]
    status: str
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    duration_seconds: Optional[int]
    error_message: Optional[str]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ChainExecutionLogResponse(BaseModel):
    """Response schema for execution logs."""
    id: UUID
    execution_id: UUID
    node_id: Optional[str]
    event_type: str
    message: str
    level: str
    timestamp: datetime
    metadata: Dict[str, Any] = Field(default_factory=dict, alias="log_metadata")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


# ============================================================================
# Validation Schemas
# ============================================================================

class ChainValidationResult(BaseModel):
    """Result of chain validation."""
    is_valid: bool
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    details: Dict[str, Any] = Field(default_factory=dict)


class ChainExecutionStatusResponse(BaseModel):
    """Quick status response for execution."""
    execution_id: UUID
    status: ChainExecutionStatus
    current_node_id: Optional[str]
    completed_nodes: List[str]
    active_edges: List[str] = Field(default_factory=list)
    node_states: Optional[Dict[str, str]] = Field(None, description="Status of each node (pending, running, completed, failed, blocked, awaiting_approval, rejected, skipped)")
    pending_approvals: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Tool calls and approval steps the run waits for when status is awaiting_approval (id, kind, tool_name, instructions, arguments, expires_at)",
    )
    progress_percentage: float = Field(0.0, ge=0.0, le=100.0)
    error_message: Optional[str]
