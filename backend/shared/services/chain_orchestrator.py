"""Chain Orchestrator Service for executing agent chains."""

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, Iterable, List, Optional, Any, Set, Tuple
from uuid import UUID, uuid4
from collections import defaultdict, deque

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.attributes import flag_modified

from shared.models.chain import (
    Chain, ChainNode, ChainEdge, ChainExecution, ChainExecutionLog,
    ChainStatus, ChainNodeType, ChainExecutionStatus
)
from shared.database.connection import get_database_session
from shared.models.agent import Agent
from shared.schemas.chain import ChainValidationResult
from shared.services.base import BaseService
from shared.services import run_recovery
from shared.services.agent_executor import AgentExecutionResult, AgentExecutorService, ExecutionStatus
from shared.schemas.chain import chain_run_usage
from shared.schemas.step_input import StepInputError, parse_fields
from shared.services.model_router import (
    ModelRoutingConfigError,
    WorkflowSpend,
    unpriced_models,
    workflow_unpriced_message,
)
from shared.services.step_limits import StepLimitsError, parse_step_limits

from opentelemetry.trace import Status, StatusCode

from ..core.tracing import workflow_span

logger = logging.getLogger(__name__)

# Spellings of edge-condition operators accepted besides the canonical ones.
CONDITION_OPERATOR_ALIASES = {
    "equals": "eq",
    "==": "eq",
    "not_equals": "neq",
    "!=": "neq",
    "starts_with": "startswith",
    "ends_with": "endswith",
}


# What a run's model_override may set. Budgets, tools and other settings of the agents and
# steps are not up to whoever starts the run. api_base is sent by the UI and not used.
MODEL_OVERRIDE_KEYS = frozenset({
    "llm_provider", "model_name", "fallback_model", "temperature", "max_tokens", "api_base",
})
MODEL_OVERRIDE_VARIABLE = "_model_override"


class ChainValidationError(Exception):
    """Raised when chain validation fails."""
    pass


class ChainExecutionError(Exception):
    """Raised when chain execution fails."""
    pass


class ChainNodeBlockedError(ChainExecutionError):
    """Raised when guardrails block an agent node. The chain stops and is marked blocked."""

    def __init__(self, message: str, node_id: Optional[str] = None, guardrails: Optional[Dict[str, Any]] = None):
        super().__init__(message)
        self.node_id = node_id
        self.guardrails = guardrails


class ChainNodeAwaitingApproval(ChainExecutionError):
    """An agent node called a tool that needs a person's approval, or an approval step was reached."""

    def __init__(self, message: str, node_id: str, approval: Dict[str, Any],
                 agent_execution_id: Optional[str] = None):
        super().__init__(message)
        self.node_id = node_id
        self.approval = approval
        self.agent_execution_id = agent_execution_id


class ChainStepRejectedError(ChainExecutionError):
    """A reviewer rejected an approval step (or it expired) and the step stops the chain."""


class ChainCostBudgetError(ChainExecutionError):
    """The workflow run's cost budget (``Chain.max_cost_usd``) doesn't allow another model call."""


class ChainPaused(Exception):
    """Nothing more can run until pending approvals are decided."""

    def __init__(self, approvals: List[Dict[str, Any]]):
        super().__init__("Waiting for approval")
        self.approvals = approvals


AWAITING_STATE = "AWAITING_APPROVAL"
REJECTED_STATE = "REJECTED"

# What an approval step does with a rejection (node config "on_reject").
ON_REJECT_STOP = "stop"
ON_REJECT_CONTINUE = "continue"

# How often a run checks whether it was cancelled while its steps are busy.
CANCEL_CHECK_SECONDS = 5


class CyclicDependencyError(ChainValidationError):
    """Raised when a cyclic dependency is detected in the chain."""
    pass


class ChainOrchestratorService(BaseService):
    """Service for orchestrating agent chains."""
    
    def __init__(
        self,
        agent_executor_service=None,
        memory_manager_service=None,
        guardrails_service=None,
        session_maker=None
    ):
        """
        Initialize chain orchestrator service.
        
        Args:
            agent_executor_service: Service for executing agents
            memory_manager_service: Service for managing memory
            guardrails_service: Service for guardrails
            session_maker: Session maker to use for parallel tasks
        """
        # ChainOrchestrator handles multiple entities, not a single model
        self.agent_executor = agent_executor_service
        self.memory_manager = memory_manager_service
        self.guardrails = guardrails_service
        self._session_maker = session_maker
        
        logger.info("Chain orchestrator service initialized")

    @property
    def session_maker(self):
        """Get the session maker, defaulting to the one from connection module."""
        if self._session_maker:
            return self._session_maker
        from shared.database.connection import AsyncSessionLocal
        return AsyncSessionLocal
    
    async def validate_chain(
        self, 
        session: AsyncSession, 
        chain_id: UUID,
        model_override: Optional[Dict[str, Any]] = None
    ) -> ChainValidationResult:
        """
        Validate chain structure and configuration.
        
        Args:
            session: Database session
            chain_id: Chain ID to validate
            model_override: The model override of the run about to start, if any
            
        Returns:
            Validation result with errors and warnings
        """
        errors = []
        warnings = []
        details = {}
        
        try:
            # Load chain
            result = await session.execute(
                select(Chain).where(Chain.id == chain_id, Chain.is_deleted.is_(False))
            )
            chain = result.scalar_one_or_none()
            
            if not chain:
                errors.append(f"Chain {chain_id} not found")
                return ChainValidationResult(
                    is_valid=False,
                    errors=errors,
                    warnings=warnings,
                    details=details
                )
            
            # Load nodes and edges
            nodes_result = await session.execute(
                select(ChainNode).where(ChainNode.chain_id == chain_id)
            )
            nodes = list(nodes_result.scalars().all())
            
            edges_result = await session.execute(
                select(ChainEdge).where(ChainEdge.chain_id == chain_id)
            )
            edges = list(edges_result.scalars().all())
            
            if not nodes:
                errors.append("Chain has no nodes")
                return ChainValidationResult(
                    is_valid=False,
                    errors=errors,
                    warnings=warnings,
                    details=details
                )
            
            # Build node map
            node_map = {node.node_id: node for node in nodes}
            details['node_count'] = len(nodes)
            details['edge_count'] = len(edges)
            
            # Validate edges reference valid nodes
            for edge in edges:
                if edge.source_node_id not in node_map:
                    errors.append(
                        f"Edge {edge.edge_id} references non-existent source node {edge.source_node_id}"
                    )
                if edge.target_node_id not in node_map:
                    errors.append(
                        f"Edge {edge.edge_id} references non-existent target node {edge.target_node_id}"
                    )
            
            # Check for cycles
            cycle_check = self._check_for_cycles(nodes, edges)
            if cycle_check['has_cycle']:
                errors.append(f"Chain contains cyclic dependencies: {cycle_check['cycle_path']}")
                details['cycle_detected'] = True
            
            # Validate agent references exist
            agent_nodes = [n for n in nodes if n.node_type == ChainNodeType.AGENT]
            for node in agent_nodes:
                try:
                    parse_step_limits(node.config)
                except StepLimitsError as e:
                    errors.append(f"Agent node {node.node_id}: {e}")
                if not node.agent_id:
                    errors.append(f"Agent node {node.node_id} has no agent_id")
                else:
                    # Check if agent exists
                    agent_result = await session.execute(
                        select(Agent).where(Agent.id == node.agent_id, Agent.is_deleted.is_(False))
                    )
                    agent = agent_result.scalar_one_or_none()
                    if not agent:
                        errors.append(f"Agent node {node.node_id} references non-existent agent {node.agent_id}")
                    elif agent.status != "active":
                        warnings.append(
                            f"Agent node {node.node_id} references inactive agent '{agent.name}'"
                        )
                    if agent and chain.max_cost_usd is not None:
                        errors.extend(self._cost_budget_errors(node, agent, model_override))
            
            for node in nodes:
                if node.node_type in (ChainNodeType.APPROVAL, ChainNodeType.INPUT):
                    errors.extend(self._approval_config_errors(node))

            # Check for disconnected nodes (orphans)
            connected_nodes = set()
            for edge in edges:
                connected_nodes.add(edge.source_node_id)
                connected_nodes.add(edge.target_node_id)
            
            disconnected = set(node_map.keys()) - connected_nodes
            if disconnected and len(node_map) > 1:  # a single-node chain needs no edges
                warnings.append(f"Chain has {len(disconnected)} disconnected nodes: {list(disconnected)}")
            
            # Check for start and end nodes
            start_nodes = [n for n in nodes if n.node_type == ChainNodeType.START]
            end_nodes = [n for n in nodes if n.node_type == ChainNodeType.END]
            
            if not start_nodes and len(nodes) > 1:
                warnings.append("Chain has no explicit start node")
            if len(start_nodes) > 1:
                warnings.append(f"Chain has multiple start nodes: {[n.node_id for n in start_nodes]}")
            if not end_nodes and len(nodes) > 1:
                warnings.append("Chain has no explicit end node")
            
            is_valid = len(errors) == 0
            
            return ChainValidationResult(
                is_valid=is_valid,
                errors=errors,
                warnings=warnings,
                details=details
            )
            
        except Exception as e:
            logger.error(f"Error validating chain {chain_id}: {e}", exc_info=True)
            errors.append(f"Validation error: {str(e)}")
            return ChainValidationResult(
                is_valid=False,
                errors=errors,
                warnings=warnings,
                details=details
            )
    
    @staticmethod
    def _approval_config_errors(node: ChainNode) -> List[str]:
        """Problems in the config of an approval step (instructions, timeout_hours,
        on_reject) or an input step (also fields)."""
        config = node.config or {}
        errors = []
        step = "Approval step"
        if node.node_type == ChainNodeType.INPUT:
            step = "Input step"
            try:
                parse_fields(config)
            except StepInputError as e:
                errors.append(f"{step} {node.node_id}: {e}")
        instructions = config.get("instructions")
        if instructions is not None and not isinstance(instructions, str):
            errors.append(f"{step} {node.node_id}: instructions must be text")
        hours = config.get("timeout_hours")
        if hours is not None and (
            isinstance(hours, bool) or not isinstance(hours, (int, float)) or not 0 <= hours <= 8760
        ):
            errors.append(f"{step} {node.node_id}: timeout_hours must be a number from 0 to 8760")
        if config.get("on_reject", ON_REJECT_STOP) not in (ON_REJECT_STOP, ON_REJECT_CONTINUE):
            errors.append(f"{step} {node.node_id}: on_reject must be 'stop' or 'continue'")
        return errors

    @staticmethod
    def _cost_budget_errors(node: ChainNode, agent: Agent, model_override: Optional[Dict[str, Any]]) -> List[str]:
        """Models of an agent node that a workflow with a cost budget can't use."""
        config = {**(agent.config or {}), **(node.config or {}), **(model_override or {})}
        try:
            unpriced = unpriced_models(config)
        except ModelRoutingConfigError as e:
            return [f"Agent node {node.node_id}: {e}"]
        return [f"Agent node {node.node_id}: {workflow_unpriced_message(p, m)}" for p, m in unpriced]

    def _check_for_cycles(
        self, 
        nodes: List[ChainNode], 
        edges: List[ChainEdge]
    ) -> Dict[str, Any]:
        """
        Check for cycles in the chain using DFS.
        
        Args:
            nodes: List of chain nodes
            edges: List of chain edges
            
        Returns:
            Dictionary with has_cycle and cycle_path
        """
        # Build adjacency list
        graph = defaultdict(list)
        for edge in edges:
            graph[edge.source_node_id].append(edge.target_node_id)
        
        visited = set()
        rec_stack = set()
        cycle_path = []
        
        def dfs(node_id: str, path: List[str]) -> bool:
            """DFS to detect cycles."""
            visited.add(node_id)
            rec_stack.add(node_id)
            path.append(node_id)
            
            for neighbor in graph.get(node_id, []):
                if neighbor not in visited:
                    if dfs(neighbor, path):
                        return True
                elif neighbor in rec_stack:
                    # Found a cycle
                    cycle_start = path.index(neighbor)
                    cycle_path.extend(path[cycle_start:] + [neighbor])
                    return True
            
            rec_stack.remove(node_id)
            path.pop()
            return False
        
        node_ids = [node.node_id for node in nodes]
        for node_id in node_ids:
            if node_id not in visited:
                if dfs(node_id, []):
                    return {'has_cycle': True, 'cycle_path': cycle_path}
        
        return {'has_cycle': False, 'cycle_path': []}
    
    def _topological_sort(
        self, 
        nodes: List[ChainNode], 
        edges: List[ChainEdge]
    ) -> List[str]:
        """
        Perform topological sort to determine execution order.
        
        Args:
            nodes: List of chain nodes
            edges: List of chain edges
            
        Returns:
            List of node IDs in execution order
            
        Raises:
            CyclicDependencyError: If the graph contains cycles
        """
        # Build adjacency list and in-degree map
        graph = defaultdict(list)
        in_degree = {node.node_id: 0 for node in nodes}
        
        for edge in edges:
            graph[edge.source_node_id].append(edge.target_node_id)
            in_degree[edge.target_node_id] = in_degree.get(edge.target_node_id, 0) + 1
        
        # Find all nodes with no incoming edges
        queue = deque([node_id for node_id, degree in in_degree.items() if degree == 0])
        result = []
        
        while queue:
            node_id = queue.popleft()
            result.append(node_id)
            
            # Reduce in-degree for neighbors
            for neighbor in graph[node_id]:
                in_degree[neighbor] -= 1
                if in_degree[neighbor] == 0:
                    queue.append(neighbor)
        
        # If result doesn't contain all nodes, there's a cycle
        if len(result) != len(nodes):
            raise CyclicDependencyError("Chain contains cyclic dependencies")
        
        return result
    
# Third-Party Dependencies

# This document tracks all third-party libraries, frameworks, and Docker images used in the AI Agent Framework project.

# **Last Updated:** January 18, 2026

# ## Recent Changes

# ### January 18, 2026 - Architecture Simplification & Google Gemini Integration
# - **Backend**: Added Google Generative AI SDK (`google-genai>=1.0.0`) for Gemini model support
# - **Backend**: Added built-in tools dependencies (requests, beautifulsoup4, pytz, jsonschema)
# - **Architecture**: Removed Camunda/Zeebe BPMN dependencies (migrated to internal workflow engine)
# - **Infrastructure**: Removed Elasticsearch dependency (no longer needed without Camunda)

# ### January 6, 2026 - Dependency Synchronization
# - **Backend**: Verified against `backend/requirements.txt`
    async def create_execution(
        self,
        session: AsyncSession,
        chain_id: UUID,
        input_data: Dict[str, Any],
        execution_name: Optional[str] = None,
        variables: Optional[Dict[str, Any]] = None,
        correlation_id: Optional[str] = None,
        model_override: Optional[Dict[str, Any]] = None,
        user_id: Optional[UUID] = None,
        chat_session_id: Optional[UUID] = None
    ) -> ChainExecution:
        """Create execution record without running it.

        ``chat_session_id`` is where the reply goes if a restart interrupts a chat's run.
        """
        if variables and MODEL_OVERRIDE_VARIABLE in variables:
            raise ChainValidationError(f"The variable {MODEL_OVERRIDE_VARIABLE} is reserved; use model_override")
        not_allowed = sorted(set(model_override or {}) - MODEL_OVERRIDE_KEYS)
        if not_allowed:
            raise ChainValidationError(
                f"model_override can't set {', '.join(not_allowed)}. "
                f"It takes {', '.join(sorted(MODEL_OVERRIDE_KEYS - {'api_base'}))}"
            )

        # Validate chain first
        validation_result = await self.validate_chain(session, chain_id, model_override)
        if not validation_result.is_valid:
            raise ChainValidationError(
                f"Chain validation failed: {', '.join(validation_result.errors)}"
            )
        
        # Prepare variables, injecting model override if present
        exec_variables = dict(variables or {})
        if model_override:
            exec_variables[MODEL_OVERRIDE_VARIABLE] = model_override

        # Create execution record
        execution = ChainExecution(
            id=uuid4(),
            chain_id=chain_id,
            execution_name=execution_name,
            status=ChainExecutionStatus.RUNNING, # Ideally QUEUED, but keeping RUNNING for now
            input_data=input_data,
            variables=exec_variables,
            node_results={},
            started_at=datetime.now(timezone.utc),
            completed_nodes=[],
            active_edges=[],
            edge_results={},
            correlation_id=correlation_id,
            triggered_by=user_id
        )
        session.add(execution)
        await run_recovery.begin(
            session, execution.id, run_recovery.KIND_CHAIN,
            {"chat_session_id": str(chat_session_id)} if chat_session_id else None,
        )
        await session.commit()
        await session.refresh(execution)
        
        # Update chain execution count
        chain_result = await session.execute(
            select(Chain).where(Chain.id == chain_id)
        )
        chain = chain_result.scalar_one()
        chain.execution_count += 1
        chain.last_executed_at = datetime.now(timezone.utc)
        await session.commit()
        
        return execution

    async def run_execution_background(self, execution_id: UUID, timeout_seconds: int = 300):
        """Run execution in a separate session (for background tasks)."""
        lease = run_recovery.held(execution_id)
        if lease is not None:
            lease.task = asyncio.current_task()
        async with get_database_session() as session:
            try:
                # Load execution
                result = await session.execute(
                    select(ChainExecution).where(ChainExecution.id == execution_id)
                )
                execution = result.scalar_one_or_none()
                if not execution:
                    logger.error(f"Execution {execution_id} not found for background run")
                    return

                # Load components
                nodes_result = await session.execute(
                    select(ChainNode).where(ChainNode.chain_id == execution.chain_id).order_by(ChainNode.order_index)
                )
                nodes = list(nodes_result.scalars().all())
                
                edges_result = await session.execute(
                    select(ChainEdge).where(ChainEdge.chain_id == execution.chain_id)
                )
                edges = list(edges_result.scalars().all())

                # Run logic
                await self._run_execution_logic(session, execution, nodes, edges, execution.input_data, timeout_seconds)
                await self._continue_if_decided(session, execution, timeout_seconds)

            except run_recovery.RunLeaseLost as e:
                logger.info(str(e))
            except Exception as e:
                logger.error(f"Background execution {execution_id} failed: {e}", exc_info=True)
            finally:
                run_recovery.drop(lease)

    async def execute_chain(
        self,
        session: AsyncSession,
        chain_id: UUID,
        input_data: Dict[str, Any],
        execution_name: Optional[str] = None,
        variables: Optional[Dict[str, Any]] = None,
        correlation_id: Optional[str] = None,
        model_override: Optional[Dict[str, Any]] = None,
        timeout_seconds: int = 300,
        user_id: Optional[UUID] = None,
        chat_session_id: Optional[UUID] = None
    ) -> ChainExecution:
        """Execute chain synchronously (legacy/backward compatibility)."""
        logger.info(f"Starting synchronous chain execution for chain {chain_id}")
        
        execution = await self.create_execution(
            session, chain_id, input_data, execution_name, variables, correlation_id, model_override, user_id,
            chat_session_id=chat_session_id,
        )
        lease = run_recovery.held(execution.id)
        if lease is not None:
            lease.task = asyncio.current_task()
        try:
            return await self._run_created(session, execution, timeout_seconds)
        finally:
            run_recovery.drop(lease)

    async def _run_created(self, session: AsyncSession, execution: ChainExecution,
                           timeout_seconds: int) -> ChainExecution:
        """Run an execution made by create_execution and wait for it."""
        chain_id = execution.chain_id
        
        # Load components for execution
        nodes_result = await session.execute(
            select(ChainNode).where(ChainNode.chain_id == chain_id).order_by(ChainNode.order_index)
        )
        nodes = list(nodes_result.scalars().all())
        
        edges_result = await session.execute(
            select(ChainEdge).where(ChainEdge.chain_id == chain_id)
        )
        edges = list(edges_result.scalars().all())

        await self._run_execution_logic(session, execution, nodes, edges, execution.input_data, timeout_seconds)
        await self._continue_if_decided(session, execution, timeout_seconds)
        return execution

    async def _continue_if_decided(self, session: AsyncSession, execution: ChainExecution,
                                   timeout_seconds: int) -> None:
        """Resume a chain that just paused if a decision came in before it paused.

        While other branches were still running the chain was not yet
        awaiting_approval, so the resume started by that decision did nothing.
        """
        if execution.status != ChainExecutionStatus.AWAITING_APPROVAL:
            return
        states = (execution.node_results or {}).get('__states__') or {}
        if await self._decided_awaiting_nodes(session, execution, states):
            await self.resume_execution(execution.id, timeout_seconds)
            await session.refresh(execution)

    async def _run_execution_logic(
        self,
        session: AsyncSession,
        execution: ChainExecution,
        nodes: List[ChainNode],
        edges: List[ChainEdge],
        input_data: Dict[str, Any],
        timeout_seconds: int,
        resume: bool = False,
        interrupted: bool = False,
    ):
        """Run the chain inside an ``invoke_workflow`` trace span."""
        with workflow_span(execution.chain_id, getattr(execution, "execution_name", None), execution.id) as span:
            await self._run_execution_logic_traced(session, execution, nodes, edges, input_data, timeout_seconds, resume, interrupted)
            status = getattr(execution.status, "value", execution.status)
            span.set_attribute("app.execution.status", str(status))
            if execution.status not in (ChainExecutionStatus.COMPLETED, ChainExecutionStatus.AWAITING_APPROVAL):
                span.set_status(Status(StatusCode.ERROR, str(status)))

    async def _run_execution_logic_traced(
        self, 
        session: AsyncSession, 
        execution: ChainExecution, 
        nodes: List[ChainNode], 
        edges: List[ChainEdge],
        input_data: Dict[str, Any],
        timeout_seconds: int,
        resume: bool = False,
        interrupted: bool = False,
    ):
        """Core execution logic wrapper with error handling and updates."""
        lease = run_recovery.held(execution.id)
        run_id = execution.id
        spend: Optional[WorkflowSpend] = None
        step_tasks: Set[asyncio.Task] = set()
        try:
            spend = await self._load_spend(session, execution)
            logger.info(f"Starting chain execution logic {execution.id} with timeout {timeout_seconds}s")
            try:
                await asyncio.wait_for(
                    self._execute_chain_internal(
                        session, execution, nodes, edges, input_data, resume=resume, interrupted=interrupted, spend=spend,
                        step_tasks=step_tasks,
                    ),
                    timeout=timeout_seconds
                )
            except ChainPaused as paused:
                # Not an error: the chain continues once someone decides.
                await run_recovery.finish(session, lease)
                execution.status = ChainExecutionStatus.AWAITING_APPROVAL
                execution.error_message = None
                await session.commit()
                await session.refresh(execution)
                logger.info(
                    f"Chain execution {execution.id} waits for {len(paused.approvals)} approval(s)"
                )
                return
            except asyncio.TimeoutError:
                logger.error(f"Chain execution {run_id} timed out after {timeout_seconds}s")
                raise ChainExecutionError(f"Chain execution timeout after {timeout_seconds} seconds")
            finally:
                await self._stop_steps(step_tasks)
            
            # Mark as completed
            await run_recovery.finish(session, lease)
            execution.status = ChainExecutionStatus.COMPLETED
            execution.completed_at = datetime.now(timezone.utc)
            if execution.started_at:
                start_dt = execution.started_at
                if start_dt.tzinfo is None:
                    start_dt = start_dt.replace(tzinfo=timezone.utc)
                execution.duration_seconds = int(
                    (execution.completed_at - start_dt).total_seconds()
                )
            
            await session.commit()
            await session.refresh(execution)
            logger.info(f"Chain execution {execution.id} completed successfully")
            
        except run_recovery.RunLeaseLost:
            # Cancelled, or another process carries it on: leave its status alone.
            await session.rollback()
            raise
        except Exception as e:
            logger.error(f"Chain execution {run_id} failed: {e}", exc_info=True)
            await self._end_failed_run(session, execution, lease)
            
            # Mark as blocked (guardrails), cancelled (a reviewer rejected a step) or failed
            blocked = isinstance(e, ChainNodeBlockedError)
            rejected = isinstance(e, ChainStepRejectedError)
            execution.status = (
                ChainExecutionStatus.BLOCKED if blocked
                else ChainExecutionStatus.CANCELLED if rejected
                else ChainExecutionStatus.FAILED
            )
            execution.error_message = str(e)
            execution.error_details = {'exception_type': type(e).__name__}
            # Other branches may still wait for a person.
            from shared.services.tool_approval import ToolApprovalService
            await ToolApprovalService(session).close_requests(
                "The workflow run ended", chain_execution_id=execution.id
            )
            # Includes calls of steps that were still running, e.g. after a timeout.
            self._save_spend(execution, spend)
            execution.completed_at = datetime.now(timezone.utc)
            if execution.started_at:
                start_dt = execution.started_at
                if start_dt.tzinfo is None:
                    start_dt = start_dt.replace(tzinfo=timezone.utc)
                execution.duration_seconds = int(
                    (execution.completed_at - start_dt).total_seconds()
                )
            
            await session.commit()
            await session.refresh(execution)
            
            # Re-raise if synchronous? No, let caller handle or just log.
            # If called from background, this exception is caught by run_execution_background
            # If called from execute_chain, it propagates.
            if blocked:
                raise ChainNodeBlockedError(str(e), node_id=e.node_id, guardrails=e.guardrails) from e
            if rejected:
                raise ChainStepRejectedError(str(e)) from e
            if isinstance(e, ChainCostBudgetError):
                raise ChainCostBudgetError(str(e)) from e
            raise ChainExecutionError(f"Chain execution failed: {str(e)}") from e
    
    @staticmethod
    async def _end_failed_run(session: AsyncSession, execution: ChainExecution,
                              lease: Optional[run_recovery.Lease]) -> None:
        """Give up the lease of a run that failed, also when the time limit cut off a database
        call of the run itself and spoiled its transaction. Left alone, the run would stay
        "running" and be taken for one that a restart interrupted."""
        try:
            await run_recovery.finish(session, lease)
        except run_recovery.RunLeaseLost:
            raise
        except Exception as e:
            logger.warning(f"Rolling back a failed workflow run: {e}")
            await session.rollback()
            await session.refresh(execution)
            await run_recovery.finish(session, lease)

    @staticmethod
    async def _stop_steps(tasks: Set[asyncio.Task]) -> None:
        """Stop steps still running when the run is over (it timed out, another branch
        ended it, or it was cancelled). They would go on calling models for nothing."""
        running = {task for task in tasks if not task.done()}
        for task in running:
            task.cancel()
        if running:
            await asyncio.wait(running, timeout=5)
        for task in tasks:
            if task.done() and not task.cancelled():
                task.exception()  # seen, so asyncio doesn't log it as forgotten

    @staticmethod
    async def _load_spend(session: AsyncSession, execution: ChainExecution) -> WorkflowSpend:
        """What the run has spent so far, with the workflow's current cost budget."""
        budget = (await session.execute(
            select(Chain.max_cost_usd).where(Chain.id == execution.chain_id)
        )).scalar_one_or_none()
        # Without a saved total (a run paused by an older version) this sums the finished steps.
        tokens, cost = chain_run_usage(execution.node_results)
        # After a restart: steps that hadn't ended spent more than that.
        saved = run_recovery.spend_so_far(execution.id)
        if saved and saved["tokens_used"] > (tokens or 0):
            tokens, cost = saved["tokens_used"], saved["cost"]
        if tokens is None:
            return WorkflowSpend(budget)
        return WorkflowSpend(budget, tokens=tokens, cost=cost)

    @staticmethod
    def _save_spend(execution: ChainExecution, spend: Optional[WorkflowSpend]) -> None:
        """Keep the run's total next to its node results. The caller commits."""
        if spend is None or not spend.tokens:
            return
        execution.node_results['__spend__'] = spend.to_dict()
        flag_modified(execution, "node_results")

    async def _execute_chain_internal(
        self,
        session: AsyncSession,
        execution: ChainExecution,
        nodes: List[ChainNode],
        edges: List[ChainEdge],
        initial_input: Dict[str, Any],
        resume: bool = False,
        interrupted: bool = False,
        spend: Optional[WorkflowSpend] = None,
        step_tasks: Optional[Set[asyncio.Task]] = None,
    ):
        """Internal method to execute chain logic with support for parallel paths and conditions.

        With ``resume`` the state saved when the chain paused for approval is
        restored, and nodes whose approval is decided carry on.

        With ``interrupted`` the run carries on after a restart. Only finished
        nodes are certain then, so routing is worked out again from their
        stored outputs; nodes that were running run again (an agent node from
        its checkpoint).
        """
        lease = run_recovery.held(execution.id)
        # 1. Build Graphs
        node_map = {node.node_id: node for node in nodes}
        adj_list = defaultdict(list)          # source -> [dest]
        reverse_adj_list = defaultdict(list)  # dest -> [source]
        
        # Edge management
        edge_map = {} # (source, target) -> edge
        incoming_edges_map = defaultdict(list) # dest -> [edge]
        
        for edge in edges:
            adj_list[edge.source_node_id].append(edge.target_node_id)
            reverse_adj_list[edge.target_node_id].append(edge.source_node_id)
            edge_map[(edge.source_node_id, edge.target_node_id)] = edge
            incoming_edges_map[edge.target_node_id].append(edge)
            
        # 2. Initialize State
        # Node Status: PENDING, RUNNING, COMPLETED, FAILED, SKIPPED
        node_states = {node.node_id: "PENDING" for node in nodes}
        
        # Active Edges: set of edge_ids that are traversed/active
        active_edges = set()
        
        # Inactive Edges: set of edge_ids that were NOT taken (condition false)
        # We need this to determine if a node should be SKIPPED (all incoming edges inactive)
        # Inactive Edges: set of edge_ids that were NOT taken (condition false)
        # We need this to determine if a node should be SKIPPED (all incoming edges inactive)
        inactive_edges = set()
        
        # Edge Results: track condition evaluation
        edge_results = {}

        
        context = {
            'input': initial_input,
            'variables': execution.variables.copy() if execution.variables else {},
            'node_outputs': {},
            'user_id': str(execution.triggered_by) if execution.triggered_by else None,
            'execution_id': str(execution.id),
            'interrupted': interrupted,
            'spend': spend,
        }
        
        # 3. Identify Initial Ready Nodes
        # Start nodes or nodes with 0 in-degree
        ready_queue = deque([
            n.node_id for n in nodes 
            if not incoming_edges_map[n.node_id] 
            or n.node_type == ChainNodeType.START
        ])

        # Agent nodes and approval steps to continue after a decision: node_id -> approval id
        resume_approvals: Dict[str, str] = {}
        if resume:
            node_results = execution.node_results or {}
            saved_states = node_results.get('__states__') or {}
            node_states.update({k: v for k, v in saved_states.items() if k in node_states})
            active_edges = set(execution.active_edges or [])
            edge_results = dict(execution.edge_results or {})
            inactive_edges = set(node_results.get('__inactive_edges__') or [])
            self._check_still_fits(node_results, node_states, edge_map.values(), active_edges | inactive_edges)
            for nid in execution.completed_nodes or []:
                if isinstance(node_results.get(nid), dict) and 'output' in node_results[nid]:
                    context['node_outputs'][nid] = node_results[nid]['output']
            decided = await self._decided_awaiting_nodes(session, execution, node_states)
            for nid, approval_id in decided.items():
                node_states[nid] = "PENDING"
                resume_approvals[nid] = approval_id
            ready_queue = deque(decided.keys())
        
        # Also include nodes where all incoming edges are from NON-EXISTENT nodes? (Orphans?)
        # Validation checks this, so assume graph is valid.
        
        running_tasks = set()

        async def finished_earlier(node_id: str):
            """A node that completed before the interruption: only its edges are evaluated again."""
            return node_id, "COMPLETED", context['node_outputs'][node_id]

        if interrupted:
            node_results = execution.node_results or {}
            self._check_still_fits(node_results, node_states)
            finished = []
            for nid in execution.completed_nodes or []:
                if nid in node_map and nid not in finished and 'output' in (node_results.get(nid) or {}):
                    finished.append(nid)
            execution.completed_nodes = finished
            for nid in finished:
                node_states[nid] = "COMPLETED"
                context['node_outputs'][nid] = node_results[nid]['output']
                task = asyncio.create_task(finished_earlier(nid))
                task.set_name(nid)
                running_tasks.add(task)
            for nid, result in node_results.items():
                if node_states.get(nid) == "PENDING" and isinstance(result, dict) and result.get("awaiting_approval"):
                    node_states[nid] = AWAITING_STATE
            decided = await self._decided_awaiting_nodes(session, execution, node_states)
            for nid, approval_id in decided.items():
                node_states[nid] = "PENDING"
                resume_approvals[nid] = approval_id
                ready_queue.append(nid)
        
        async def process_node_task(node_id: str):
            """Execute a single node."""
            resume_approval_id = resume_approvals.pop(node_id, None)
            # Create a dedicated session for this task to allow parallel execution
            # Use the session_maker to ensure we use the same DB as the main loop (Real DB or Test DB)
            async with self.session_maker() as task_session:
                node = node_map[node_id]
                node_states[node_id] = "RUNNING"
                node_input = None
                
                # Log Start
                await self._log_execution_event(
                    task_session, execution.id, node_id, "node_started",
                    f"Starting execution of node {node.label}", "INFO"
                )
                
                try:
                    # Prepare Input
                    # Note: We pass active_edges to ensure we only aggregate from active paths
                    node_input = self._prepare_node_input(node, context, incoming_edges_map, active_edges)
                    
                    # Execute Logic
                    # We pass the task_session to ensure isolation
                    if resume_approval_id:
                        # Inputs were recorded when the node paused.
                        node_input = (execution.node_results.get(node_id) or {}).get("input", node_input)
                        node_output = await self._resume_decided_node(
                            task_session, node, resume_approval_id, node_input, context
                        )
                    else:
                        node_output = await self._execute_node(task_session, node, node_input, context)
                    
                    # Store Output
                    # context['node_outputs'] stores just the output for easy chaining
                    context['node_outputs'][node_id] = node_output
                    
                    # execution.node_results stores full trace (input + output)
                    execution.node_results[node_id] = {
                        "input": node_input,
                        "output": node_output,
                        "timestamp": datetime.now(timezone.utc).isoformat()
                    }
                    usage = context.get('node_usage', {}).pop(node_id, None)
                    if usage is not None:
                        execution.node_results[node_id]["usage"] = usage
                    execution.completed_nodes.append(node_id)
                    
                    # Mark JSONB fields as modified so SQLAlchemy persists changes
                    flag_modified(execution, "node_results")
                    flag_modified(execution, "completed_nodes")
                    
                    # Log Success
                    await self._log_execution_event(
                        task_session, execution.id, node_id, "node_completed",
                        f"Node {node.label} completed", "INFO", output_data=node_output
                    )
                    
                    await task_session.commit()
                    return node_id, "COMPLETED", node_output
                    
                except run_recovery.RunLeaseLost:
                    raise
                except ChainNodeAwaitingApproval as e:
                    execution.node_results[node_id] = {
                        "input": node_input,
                        "awaiting_approval": True,
                        "approval": e.approval,
                        "agent_execution_id": e.agent_execution_id,
                        "timestamp": datetime.now(timezone.utc).isoformat()
                    }
                    flag_modified(execution, "node_results")
                    await self._log_execution_event(
                        task_session, execution.id, node_id, "node_awaiting_approval",
                        str(e), "INFO"
                    )
                    await task_session.commit()
                    return node_id, AWAITING_STATE, e
                except ChainStepRejectedError as e:
                    execution.node_results[node_id] = {
                        **(execution.node_results.get(node_id) or {}),
                        "awaiting_approval": False,
                        "rejected": True,
                        "error": str(e),
                        "timestamp": datetime.now(timezone.utc).isoformat()
                    }
                    flag_modified(execution, "node_results")
                    await self._log_execution_event(
                        task_session, execution.id, node_id, "node_rejected", str(e), "WARNING"
                    )
                    await task_session.commit()
                    return node_id, REJECTED_STATE, e
                except ChainNodeBlockedError as e:
                    logger.warning(f"Node {node_id} blocked by guardrails: {e}")
                    execution.node_results[node_id] = {
                        "input": node_input,
                        "blocked": True,
                        "error": str(e),
                        "guardrails": e.guardrails,
                        "timestamp": datetime.now(timezone.utc).isoformat()
                    }
                    flag_modified(execution, "node_results")
                    await self._log_execution_event(
                        task_session, execution.id, node_id, "node_blocked",
                        f"Node {node.label} blocked by guardrails: {str(e)}", "WARNING", error_message=str(e)
                    )
                    await task_session.commit()
                    return node_id, "BLOCKED", e
                except ChainCostBudgetError as e:
                    logger.warning(f"Node {node_id} stopped: {e}")
                    execution.node_results[node_id] = {
                        "input": node_input,
                        "error": str(e),
                        "timestamp": datetime.now(timezone.utc).isoformat()
                    }
                    usage = context.get('node_usage', {}).pop(node_id, None)
                    if usage is not None:
                        execution.node_results[node_id]["usage"] = usage
                    flag_modified(execution, "node_results")
                    await self._log_execution_event(
                        task_session, execution.id, node_id, "node_failed",
                        f"Node {node.label} stopped: {e}", "ERROR", error_message=str(e)
                    )
                    await task_session.commit()
                    return node_id, "FAILED", e
                except Exception as e:
                    logger.error(f"Error executing node {node_id}: {e}", exc_info=True)
                    await self._log_execution_event(
                        task_session, execution.id, node_id, "node_failed",
                        f"Node {node.label} failed: {str(e)}", "ERROR", error_message=str(e)
                    )
                    await task_session.commit()
                    return node_id, "FAILED", None
        
        # 4. Execution Loop
        while ready_queue or running_tasks:
            
            # Launch new tasks
            while ready_queue:
                node_id = ready_queue.popleft()
                if node_states[node_id] != "PENDING":
                    continue
                
                # Update DB to show Running
                # Update DB to show Running
                execution.current_node_id = node_id
                
                # Persist intermediate state
                execution.active_edges = list(active_edges)
                execution.edge_results = edge_results
                await run_recovery.fence(session, lease)
                await session.commit() 
 
                
                task = asyncio.create_task(process_node_task(node_id))
                task.set_name(node_id)
                if step_tasks is not None:
                    step_tasks.add(task)
                running_tasks.add(task)
            
            if not running_tasks:
                break
                
            # Wait for ONE task to complete
            done, pending = await asyncio.wait(
                running_tasks, 
                timeout=CANCEL_CHECK_SECONDS,
                return_when=asyncio.FIRST_COMPLETED
            )
            # Without a finished task only the fence below matters: it ends a cancelled run.
            running_tasks = pending
            
            for task in done:
                node_id = task.get_name()
                try:
                    nid, status, output = await task
                    node_states[node_id] = status
                    self._save_spend(execution, spend)
                    if status == AWAITING_STATE:
                        # Other branches carry on; the chain pauses when nothing else can run.
                        continue
                    
                    if status in ("FAILED", "BLOCKED", REJECTED_STATE):
                        # Keep per-node states so the UI can show which node stopped the chain
                        execution.node_results['__states__'] = dict(node_states)
                        flag_modified(execution, "node_results")
                        if status in ("BLOCKED", REJECTED_STATE) or isinstance(output, ChainCostBudgetError):
                            raise output
                        raise ChainExecutionError(f"Node {node_id} failed")
                    
                    # If Completed, evaluate successors
                    if status == "COMPLETED":
                        # Check outgoing edges
                        successors = adj_list[node_id]
                        for succ_id in successors:
                            edge = edge_map.get((node_id, succ_id))
                            if not edge: continue
                            
                            is_met = True
                            if edge.condition:
                                is_met = self._evaluate_condition(edge.condition, output)
                            
                            if is_met:

                                active_edges.add(edge.edge_id)
                                edge_results[edge.edge_id] = {"met": True, "output": output}
                            else:
                                inactive_edges.add(edge.edge_id)
                                edge_results[edge.edge_id] = {"met": False, "output": output}
                        
                        # Check readiness of all successors
                        # For each successor, check if ALL incoming edges are resolved
                        for succ_id in successors:
                            succ_incoming = incoming_edges_map[succ_id]
                            
                            all_resolved = True
                            any_active = False
                            
                            for in_edge in succ_incoming:
                                if in_edge.edge_id in active_edges:
                                    any_active = True
                                elif in_edge.edge_id in inactive_edges:
                                    pass # Resolved as inactive
                                else:
                                    # Not resolved yet (source node not done?)
                                    # Check source node status
                                    # Actually simpler: just check if edge_id is in active or inactive sets
                                    all_resolved = False
                                    break
                            
                            if all_resolved:
                                if any_active:
                                    # Ready to run
                                    if node_states[succ_id] == "PENDING":
                                        ready_queue.append(succ_id)
                                else:
                                    # All incoming edges inactive -> SKIP
                                    if node_states[succ_id] == "PENDING":
                                        node_states[succ_id] = "SKIPPED"
                                        # Propagate SKIP to its successors?
                                        # To propagate, we treat it as "Done" but with no output/active edges
                                        # So outgoing edges are ALL inactive?
                                        # Yes.
                                        
                                        # Queue it for "Skip Processing" - simply iterate recursively or add to queue?
                                        # Let's handle it immediately here
                                        queue_to_skip = deque([succ_id])
                                        while queue_to_skip:
                                            skip_nid = queue_to_skip.popleft()
                                            
                                            # Log log?
                                            # await self._log_execution_event(session, execution.id, skip_nid, "node_skipped", "Node skipped due to conditions", "INFO")
                                            
                                            # Mark outgoing edges inactive
                                            for out_succ in adj_list[skip_nid]:
                                                out_edge = edge_map.get((skip_nid, out_succ))
                                                if out_edge:
                                                    inactive_edges.add(out_edge.edge_id)
                                                
                                                # Check if successor is now fully inactive-resolved
                                                succ_inc = incoming_edges_map[out_succ]
                                                succ_all_resolved = True
                                                succ_any_active = False
                                                for sie in succ_inc:
                                                    if sie.edge_id in active_edges:
                                                        succ_any_active = True
                                                    elif sie.edge_id not in inactive_edges:
                                                        succ_all_resolved = False
                                                        break
                                                
                                                if succ_all_resolved and not succ_any_active:
                                                    if node_states[out_succ] == "PENDING":
                                                        node_states[out_succ] = "SKIPPED"
                                                        queue_to_skip.append(out_succ)
                                                elif succ_all_resolved and node_states[out_succ] == "PENDING":
                                                    # Another branch already reached it; this skip was the last edge it waited for.
                                                    ready_queue.append(out_succ)

                except (ChainExecutionError, run_recovery.RunLeaseLost):
                    raise
                except Exception as e:
                    logger.error(f"Unexpected error in execution loop: {e}", exc_info=True)
                    raise ChainExecutionError(f"Trapped error: {e}")

            # Keep finished nodes even while other branches still run.
            # Marked again: a step that finished during an earlier commit was taken for saved.
            if done:
                flag_modified(execution, "node_results")
                flag_modified(execution, "completed_nodes")
            await run_recovery.fence(session, lease)
            await session.commit()

        awaiting = [nid for nid, st in node_states.items() if st == AWAITING_STATE]
        if awaiting:
            execution.active_edges = list(active_edges)
            execution.edge_results = edge_results
            execution.node_results['__states__'] = dict(node_states)
            execution.node_results['__inactive_edges__'] = sorted(inactive_edges)
            flag_modified(execution, "node_results")
            flag_modified(execution, "active_edges")
            flag_modified(execution, "edge_results")
            flag_modified(execution, "completed_nodes")
            await session.commit()
            raise ChainPaused([execution.node_results[nid].get("approval", {}) for nid in awaiting])

        # Set final output
        # Find END nodes that were COMPLETED
        end_nodes = [n for n in nodes if n.node_type == ChainNodeType.END and node_states[n.node_id] == "COMPLETED"]
        if end_nodes and end_nodes[0].node_id in context['node_outputs']:
             execution.output_data = context['node_outputs'][end_nodes[0].node_id]
        else:
            # Fallback: get last completed node
            if execution.completed_nodes:
                last_node_id = execution.completed_nodes[-1]
                execution.output_data = context['node_outputs'].get(last_node_id, {})
            else:
                execution.output_data = {}
        
        # Save execution state
        execution.active_edges = list(active_edges)
        
        # Save node states in metadata or some field? 
        # (For later UI feature)
        execution.node_results['__states__'] = node_states
        execution.completed_nodes = list(execution.completed_nodes) # Ensure list
        
        # Mark JSONB fields as modified for final commit
        flag_modified(execution, "node_results")
        flag_modified(execution, "active_edges")
        flag_modified(execution, "completed_nodes")
        
        await session.commit()
    def _evaluate_condition(self, condition: Dict[str, Any], source_output: Any) -> bool:
        """
        Evaluate if a condition is met based on the source node's output.
        
        Condition format:
        {
            "rules": [
                {
                    "field": "key_in_output",
                    "operator": "eq|neq|contains|startswith|endswith|gt|lt|exists",
                    "value": "expected_value"
                }
            ],
            "logic": "AND"  # or "OR" (default AND)
        }
        
        If source_output is not a dict, 'field' access works if field is empty or special val?
        Assume source_output is typically a dict (JSON).
        """
        if not condition:
            return True

        # Handle simplified/legacy condition format (from seed_data.py)
        if "type" in condition:
            cond_type = condition["type"]
            if cond_type == "json_contains":
                field = condition.get("field")
                expected_value = condition.get("value")
                
                # Resolve value logic (duplicated from rules loop for now)
                actual_value = source_output
                if isinstance(source_output, dict) and field:
                    parts = field.split('.')
                    current = source_output
                    found = True
                    for part in parts:
                        if isinstance(current, dict) and part in current:
                            current = current[part]
                        else:
                            found = False
                            break
                    if found:
                        actual_value = current
                    else:
                        actual_value = None
                elif field:
                    actual_value = None
                    
                # Strict comparison for boolean, string looseness for others?
                # Matching logic from rules:
                return str(actual_value) == str(expected_value)
            return False

        if not condition.get("rules"):
            return True
            
        rules = condition.get("rules", [])
        logic = condition.get("logic", "AND").upper()
        
        results = []
        for rule in rules:
            field = rule.get("field")
            operator = rule.get("operator", "eq")
            # The edge dialog in the UI saves "equals"; older chains may use other spellings.
            operator = CONDITION_OPERATOR_ALIASES.get(str(operator).lower(), str(operator).lower())
            expected_value = rule.get("value")
            
            # Get actual value
            actual_value = source_output
            if isinstance(source_output, dict) and field:
                # Support dot notation
                parts = field.split('.')
                current = source_output
                found = True
                for part in parts:
                    if isinstance(current, dict) and part in current:
                        current = current[part]
                    else:
                        found = False
                        break
                
                if found:
                    actual_value = current
                else:
                    actual_value = None
            elif field:
                # Field specified but output is not dict
                actual_value = None
                
            # Compare
            match = False
            try:
                if operator == "eq":
                    match = str(actual_value) == str(expected_value)
                elif operator == "neq":
                    match = str(actual_value) != str(expected_value)
                elif operator == "contains":
                    match = str(expected_value) in str(actual_value)
                elif operator == "startswith":
                    match = str(actual_value).startswith(str(expected_value))
                elif operator == "endswith":
                    match = str(actual_value).endswith(str(expected_value))
                elif operator == "gt":
                    match = float(actual_value) > float(expected_value)
                elif operator == "lt":
                    match = float(actual_value) < float(expected_value)
                elif operator == "exists":
                    match = actual_value is not None
                else:
                    logger.warning(f"Unknown condition operator '{operator}': rule never matches")
            except Exception:
                match = False
                
            results.append(match)
            
        if not results:
            return True
            
        if logic == "OR":
            return any(results)
        else:
            return all(results)

    def _resolve_value(self, value: Any, context: Dict[str, Any]) -> Any:
        """Resolve value from context variables or node outputs."""
        if isinstance(value, str) and "{{" in value and "}}" in value:
            # Simple replacement for now (can be enhanced with regex or jinja2)
            # Handle direct reference: {{node_id.field}}
            if value.startswith("{{") and value.endswith("}}"):
                path = value[2:-2].strip().split('.')
                if len(path) == 2:
                    node_id, field = path
                    
                    # Handle special prefixes
                    if node_id == "input":
                        if isinstance(context['input'], dict):
                            return context['input'].get(field)
                        return context['input'] if not field else None
                    
                    if node_id == "variables":
                        return context['variables'].get(field)

                    # Check node_outputs first
                    node_output = context['node_outputs'].get(node_id, {})
                    if isinstance(node_output, dict):
                        return node_output.get(field)
                    return None # Reference failed
                elif len(path) == 1:
                    # Referencing simpler things?
                     pass
            
            # Handle string interpolation if needed, but for now stick to direct object mapping
        return value

    def _prepare_node_input(
        self,
        node: ChainNode,
        context: Dict[str, Any],
        incoming_edges_map: Dict[str, List],  # Changed from graph
        active_edges: Optional[Set[str]] = None
    ) -> Dict[str, Any]:
        """
        Prepare input data for a node based on its predecessors.
        Only considers ACTIVE edges if active_edges is provided.
        
        Edges without conditions simply pass data through from predecessor to successor.
        """
        # 1. Determine base input from connection flow
        base_input = {}
        
        # Find active predecessor nodes via incoming edges
        predecessors = []
        incoming_edges = incoming_edges_map.get(node.node_id, [])
        
        for edge in incoming_edges:
            # If active_edges is None, consider all (no condition filtering)
            # If active_edges is set, edge must be in it
            if active_edges is None or edge.edge_id in active_edges:
                predecessors.append(edge.source_node_id)
        
        if not predecessors:
            # No active predecessors - use initial input
            base_input = context['input']
            
        elif len(predecessors) == 1:
            # Single predecessor - pass through its output
            base_input = context['node_outputs'].get(predecessors[0], {})
        else:
            # Multiple active predecessors - aggregate outputs
            base_input = {
                'inputs': [context['node_outputs'].get(pred_id, {}) for pred_id in predecessors]
            }
            
        # 2. Apply Input Mapping if defined (overrides/augments base input)
        input_map = (node.config or {}).get('input_map')
        if input_map:
            mapped_input = {}
            for key, value in input_map.items():
                mapped_input[key] = self._resolve_value(value, context)
            
            # If base_input is a dict, merge mapping INTO it (mapping takes precedence)
            if isinstance(base_input, dict):
                # We want a new dict with base keys + mapped keys
                # If mapped key conflicts, it overwrites
                return {**base_input, **mapped_input}
            else:
                # If base_input is string/list, we can't easily merge. 
                # If input_map is present, it implies we want structured input.
                # So we simply return the mapped_input, assuming user knows what they want.
                # Unless we define a convention like 'base_content' key.
                return mapped_input
                
        return base_input

    
    async def _execute_node(
        self,
        session: AsyncSession,
        node: ChainNode,
        input_data: Dict[str, Any],
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Execute a single node based on its type."""
        if node.node_type == ChainNodeType.AGENT:
            return await self._execute_agent_node(session, node, input_data, context)
        elif node.node_type == ChainNodeType.AGGREGATOR:
            return await self._execute_aggregator_node(node, input_data, context)
        elif node.node_type == ChainNodeType.CONDITION:
            return await self._execute_condition_node(node, input_data, context)
        elif node.node_type in (ChainNodeType.APPROVAL, ChainNodeType.INPUT):
            return await self._execute_approval_node(session, node, input_data, context)
        elif node.node_type in [ChainNodeType.START, ChainNodeType.END]:
            # Pass-through nodes
            return input_data
        elif node.node_type == ChainNodeType.PARALLEL_SPLIT:
            # Pass input to all outgoing edges
            return input_data
        elif node.node_type == ChainNodeType.PARALLEL_JOIN:
            # Aggregate inputs (already done in prepare_node_input)
            return input_data
        else:
            logger.warning(f"Unknown node type: {node.node_type}, treating as pass-through")
            return input_data
    
    async def _execute_approval_node(
        self,
        session: AsyncSession,
        node: ChainNode,
        input_data: Any,
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Ask a person to approve what reached this step, or to fill in the
        fields of an input step. Always pauses: the
        chain continues in _resume_approval_node once someone decides."""
        from shared.services.tool_approval import ToolApprovalService, approval_summary

        # Not for a run that was cancelled or ended meanwhile: nobody would close the request.
        await run_recovery.fence(session, run_recovery.held(context.get('execution_id')))
        config = node.config or {}
        asks_input = node.node_type == ChainNodeType.INPUT
        approval = None
        if context.get('interrupted'):
            # The backend may have stopped after asking, before the workflow noted it.
            approval = await ToolApprovalService(session).step_request(context['execution_id'], node.node_id)
        if approval is None:
            approval = await ToolApprovalService(session).create_step_request(
                label=node.label,
                data=input_data if isinstance(input_data, dict) else {"input": input_data},
                instructions=config.get("instructions"),
                timeout_hours=config.get("timeout_hours"),
                chain_execution_id=context.get('execution_id'),
                chain_node_id=node.node_id,
                user_id=context.get('user_id'),
                fields=parse_fields(config) if asks_input else None,
            )
        raise ChainNodeAwaitingApproval(
            f"Step {node.label} waits for {'input' if asks_input else 'approval'}", node_id=node.node_id, approval=approval_summary(approval),
        )

    async def _resume_decided_node(self, session: AsyncSession, node: ChainNode, approval_id: str,
                                   node_input: Any, context: Dict[str, Any]) -> Dict[str, Any]:
        """Continue a paused node once its approval is decided."""
        from shared.models.tool_approval import ToolApproval

        approval = await session.get(ToolApproval, UUID(str(approval_id)))
        if approval is None:
            raise ChainExecutionError(f"Approval {approval_id} for node {node.node_id} not found")
        # The row, not the node, says what was approved: the chain may have been edited since.
        if approval.is_workflow_step:
            return await self._resume_approval_node(session, node, approval, node_input)
        return await self._resume_agent_node(session, node, approval, context)

    async def _resume_approval_node(self, session: AsyncSession, node: ChainNode, approval: Any,
                                    node_input: Any) -> Dict[str, Any]:
        """The step's output: its input, the answers of an input step and the
        decision, for the next nodes and edge conditions."""
        from shared.models.tool_approval import ToolApprovalStatus

        if approval.resumed_at is None:
            approval.resumed_at = datetime.now(timezone.utc)
            await session.commit()
        approved = approval.status == ToolApprovalStatus.APPROVED.value
        if not approved and (node.config or {}).get("on_reject", ON_REJECT_STOP) != ON_REJECT_CONTINUE:
            asked_input = approval.input_fields is not None
            if approval.status == ToolApprovalStatus.EXPIRED.value:
                verb = "answered" if asked_input else "approved"
                raise ChainStepRejectedError(f"Nobody {verb} the step {node.label} in time, so the workflow stopped.")
            who = "Someone declined" if asked_input else "A reviewer rejected"
            message = f"{who} the step {node.label}, so the workflow stopped."
            if approval.decision_reason:
                message += f" Reason: {approval.decision_reason}"
            raise ChainStepRejectedError(message)
        output = dict(node_input) if isinstance(node_input, dict) else {"input": node_input}
        output["approval"] = {
            "decision": approval.status,
            "reason": approval.decision_reason,
            "decided_by": str(approval.decided_by) if approval.decided_by else None,
            "decided_at": approval.decided_at.isoformat() if approval.decided_at else None,
        }
        # Answers from an earlier step stay known when another step follows it.
        given = {a["name"]: a for a in self._earlier_answers(node_input)}
        if approved and approval.input_fields is not None:
            answers = approval.input_values or {}
            output.update(answers)
            for field in approval.input_fields:
                given[field.name] = {"name": field.name, "label": field.title, "value": answers.get(field.name)}
        if given:
            output["approval"]["answers"] = list(given.values())
        return output

    @staticmethod
    def _earlier_answers(data: Any) -> List[Dict[str, Any]]:
        """The answers of earlier input steps in a step's data. Whoever starts a run can
        send an ``approval`` of their own, so entries that aren't answers are left out."""
        approval = data.get("approval") if isinstance(data, dict) else None
        answers = approval.get("answers") if isinstance(approval, dict) else None
        if not isinstance(answers, list):
            return []
        return [
            a for a in answers
            if isinstance(a, dict) and isinstance(a.get("name"), str) and isinstance(a.get("label"), str) and "value" in a
        ]

    @classmethod
    def _with_answers(cls, input_data: Any) -> Any:
        """Add an input step's answers to the message of the agent that follows it.

        An agent given a ``message`` (or ``input``) reads only that, so the
        other answers would be lost. Data with neither reaches it whole.
        """
        answers = cls._earlier_answers(input_data)
        if not answers:
            return input_data
        key = next((k for k in ("message", "input") if k in input_data), None)
        lines = [
            f"{a['label']}: {a['value']}" for a in answers
            if a["name"] != key and a["value"] not in (None, "")
        ]
        if key is None or not lines:
            return input_data
        return {**input_data, key: "\n".join([f"{input_data[key]}\n", *lines])}

    async def _execute_agent_node(
        self,
        session: AsyncSession,
        node: ChainNode,
        input_data: Dict[str, Any],
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Execute an agent node."""
        logger.info(f"DEBUG: _execute_agent_node Input: {input_data.keys()}")
        
        if not self.agent_executor:
            self.agent_executor = AgentExecutorService(session)
        
        if not node.agent_id:
            raise ChainExecutionError(f"Agent node {node.node_id} has no agent_id")
        
        # Load agent
        agent_result = await session.execute(
            select(Agent).where(Agent.id == node.agent_id)
        )
        agent = agent_result.scalar_one_or_none()
        
        if not agent:
            raise ChainExecutionError(f"Agent {node.agent_id} not found")
        
        # Execute agent
        logger.info(f"Executing agent {agent.name} (node {node.node_id})")
        
        # Prepare agent logic with support for Structured Output
        output_schema = (node.config or {}).get('output_schema')
        
        # Always create a new executor with the CURRENT session to support parallelism
        # self.agent_executor might hold a shared/stale session
        local_agent_executor = AgentExecutorService(session)
        
        # Prepare input
        processed_input = self._with_answers(input_data)
        
        # Inject output schema instruction if provided
        if output_schema:
            try:
                import json
                schema_str = json.dumps(output_schema, indent=2)
                instruction = f"\n\nIMPORTANT: You MUST return your response in a valid JSON format matching this schema:\n{schema_str}\n\nDo not include any other text."
                
                # If input is string, append
                if isinstance(processed_input, str):
                    processed_input += instruction
                # If input is dict, append to 'message' or 'content' key
                elif isinstance(processed_input, dict):
                    # Create a copy to avoid mutating original input_data
                    processed_input = processed_input.copy()
                    if 'message' in processed_input and isinstance(processed_input['message'], str):
                        processed_input['message'] += instruction
                    else:
                        # Fallback: add to system_instruction if possible, or just log warning that we couldn't inject
                        processed_input['_system_instruction_injection'] = instruction
            except Exception as e:
                logger.warning(f"Failed to inject output schema instruction: {e}")
        
        logger.info(f"[CHAIN] Executing agent node {node.node_id} (agent: {agent.name})")
        logger.debug(f"[CHAIN] Agent node input_data: {input_data}")
        
        # Check for model override in variables
        model_override = context.get('variables', {}).get(MODEL_OVERRIDE_VARIABLE)
        
        # Prepare execution config
        execution_config = node.config or {}
        if model_override:
            # Merge override into config (override wins). Ensure we don't mutate the original node.config
            execution_config = {**execution_config, **model_override}
            logger.info(f"[CHAIN] Applying model override to agent execution: {model_override}")

        lease = run_recovery.held(context.get('execution_id'))
        saved = None
        if context.get('interrupted'):
            saved = await run_recovery.step_checkpoint(session, context['execution_id'], node.node_id)
        if saved:
            execution_result = await self._continue_agent_step(local_agent_executor, saved, context.get('spend'))
        else:
            execution_result = await local_agent_executor.execute_agent(
                agent_id=str(agent.id),
                input_data=processed_input,
                config=execution_config,
                user_id=context.get('user_id'),
                chain_execution_id=context.get('execution_id'),
                chain_node_id=node.node_id,
                workflow_spend=context.get('spend'),
                step_timeout_seconds=parse_step_limits(node.config).timeout_seconds,
            )
        execution_result = await self._retry_failed_step(session, node, context, lease, execution_result)
        self._record_node_usage(context, node.node_id, execution_result)
        self._stop_if_over_budget(context.get('spend'), execution_result)
        return self._agent_node_output(node, agent, execution_result)

    async def _retry_failed_step(self, session: AsyncSession, node: ChainNode, context: Dict[str, Any],
                                 lease: Optional[run_recovery.Lease],
                                 result: AgentExecutionResult) -> AgentExecutionResult:
        """Repeat a failed agent step as often as its ``retryAttempts`` allow, and return the last result.

        Not repeated: steps stopped by guardrails, waiting for approval, out of
        budget or set up wrong. ``lease`` is the workflow run's, taken before the
        first attempt, so a run that ended meanwhile isn't carried on.
        """
        limits = parse_step_limits(node.config)
        if limits.retries == 0 or lease is None:
            return result
        while getattr(result.status, "value", result.status) == ExecutionStatus.FAILED.value:
            # The attempt count is part of the state, so a restart doesn't start it again.
            saved = await run_recovery.step_checkpoint(session, lease.run_id, node.node_id) or {}
            state = saved.get("retry")
            if not state:
                break
            attempt = state["context"].get("attempt", 1)
            if attempt > limits.retries:
                break
            message = (
                f"Node {node.label} failed (attempt {attempt} of {limits.retries + 1}): {result.error_message}. "
                f"Trying again in {limits.retry_delay_seconds:g} s"
            )
            logger.warning(f"[CHAIN] {message}")
            await self._log_execution_event(session, lease.run_id, node.node_id, "node_retry", message, "WARNING")
            await session.commit()
            await asyncio.sleep(limits.retry_delay_seconds)
            state = {**state, "context": {
                **state["context"], "attempt": attempt + 1, "step_timeout_seconds": limits.timeout_seconds,
            }}
            result = await AgentExecutorService(session).retry_step(state, lease, context.get('spend'))
        return result

    @staticmethod
    async def _continue_agent_step(executor: AgentExecutorService, saved: Dict[str, Any],
                                   spend: Optional[WorkflowSpend] = None) -> AgentExecutionResult:
        """The result of an agent step that was interrupted: kept if it had ended, else continued."""
        if saved.get("mode") == "done":
            return AgentExecutionResult(**saved["result"])
        return await executor.resume_interrupted(saved, workflow_spend=spend)

    async def _resume_agent_node(self, session: AsyncSession, node: ChainNode, approval: Any,
                                 context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Continue an agent node's run after its tool call was decided."""
        agent = (await session.execute(select(Agent).where(Agent.id == node.agent_id))).scalar_one_or_none()
        if not agent:
            raise ChainExecutionError(f"Agent {node.agent_id} not found")
        if approval.resumed_at is None:
            approval.resumed_at = datetime.now(timezone.utc)
            await session.commit()
        spend = (context or {}).get('spend')
        lease = run_recovery.held((context or {}).get('execution_id'))
        saved = None
        if context and context.get('interrupted'):
            saved = await run_recovery.step_checkpoint(session, context['execution_id'], node.node_id)
        if saved and not self._is_pause_for(saved, approval):
            # It had already carried on after the decision when it was interrupted.
            execution_result = await self._continue_agent_step(AgentExecutorService(session), saved, spend)
        else:
            execution_result = await AgentExecutorService(session).resume_after_approval(
                approval.resume_state or {}, workflow_spend=spend
            )
        if context is not None:
            execution_result = await self._retry_failed_step(session, node, context, lease, execution_result)
            self._record_node_usage(context, node.node_id, execution_result)
        self._stop_if_over_budget(spend, execution_result)
        return self._agent_node_output(node, agent, execution_result)

    @staticmethod
    def _is_pause_for(saved: Dict[str, Any], approval: Any) -> bool:
        """Whether a step's checkpoint is the pause that this approval decided."""
        result = saved.get("result") or {}
        return (
            result.get("status") == ExecutionStatus.AWAITING_APPROVAL.value
            and ((result.get("output_data") or {}).get("approval") or {}).get("id") == str(approval.id)
        )

    @staticmethod
    def _stop_if_over_budget(spend: Optional[WorkflowSpend], execution_result) -> None:
        """Stop the workflow when its cost budget stopped this step.

        Other failed steps pass an error on to the next node instead.
        """
        status = getattr(execution_result.status, "value", execution_result.status)
        if spend is not None and spend.stopped_by is not None and status == "failed":
            raise ChainCostBudgetError(str(spend.stopped_by)) from spend.stopped_by

    @staticmethod
    def _record_node_usage(context: Dict[str, Any], node_id: str, execution_result) -> None:
        """Keep an agent node's tokens and cost for its node_results entry (not its output)."""
        tokens = getattr(execution_result, "tokens_used", None)
        if tokens is None:
            return
        context.setdefault('node_usage', {})[node_id] = {
            "tokens_used": tokens,
            "cost": getattr(execution_result, "cost", None),
            "agent_execution_id": getattr(execution_result, "execution_id", None),
        }

    @staticmethod
    def _check_still_fits(node_results: Dict[str, Any], node_states: Dict[str, str],
                          edges: Iterable[ChainEdge] = (), decided_edges: Set[str] = frozenset()) -> None:
        """Fail a run whose workflow was edited, while it waited, in a way it can't continue from.

        Without the waiting step nothing would run any more, and the run would
        end as completed. A connection added after a finished step was never
        decided, so the step it leads to would wait for it forever.
        """
        problem = None
        for node_id, result in node_results.items():
            if node_id not in node_states and isinstance(result, dict) and result.get("awaiting_approval"):
                problem = f"the step {node_id} it waited at is gone"
        for edge in edges:
            if node_states.get(edge.source_node_id) in ("COMPLETED", "SKIPPED") and edge.edge_id not in decided_edges:
                problem = f"the connection from {edge.source_node_id} to {edge.target_node_id} is new"
        if problem:
            raise ChainExecutionError(
                f"The workflow was changed while this run was waiting, so it can't continue: {problem}. Run it again"
            )

    async def _decided_awaiting_nodes(self, session: AsyncSession, execution: ChainExecution,
                                      node_states: Dict[str, str]) -> Dict[str, str]:
        """Paused nodes whose approval has been decided: node_id -> approval id."""
        from shared.models.tool_approval import ToolApproval, ToolApprovalStatus

        waiting = {}
        for nid, state in node_states.items():
            if state != AWAITING_STATE:
                continue
            approval_id = ((execution.node_results or {}).get(nid) or {}).get("approval", {}).get("id")
            if approval_id:
                waiting[nid] = approval_id
        if not waiting:
            return {}
        rows = await session.execute(
            select(ToolApproval.id, ToolApproval.status)
            .where(ToolApproval.id.in_([UUID(a) for a in waiting.values()]))
        )
        decided_ids = {str(i) for i, st in rows.all() if st != ToolApprovalStatus.PENDING.value}
        return {nid: aid for nid, aid in waiting.items() if aid in decided_ids}

    @staticmethod
    async def _claim_paused(session: AsyncSession, execution_id: UUID) -> bool:
        """Set a paused chain running again and lease it. False if it isn't paused, so only one resume runs."""
        from sqlalchemy import update as sa_update

        claimed = await session.execute(
            sa_update(ChainExecution)
            .where(ChainExecution.id == execution_id)
            .where(ChainExecution.status == ChainExecutionStatus.AWAITING_APPROVAL.value)
            .values(status=ChainExecutionStatus.RUNNING.value)
            .execution_options(synchronize_session=False)
        )
        if claimed.rowcount == 1:
            lease = await run_recovery.begin(session, execution_id, run_recovery.KIND_CHAIN)
            lease.task = asyncio.current_task()
        await session.commit()
        return claimed.rowcount == 1

    async def resume_execution(self, execution_id: UUID, timeout_seconds: int = 300) -> Optional[ChainExecution]:
        """Continue a chain paused for approval. Does nothing if it isn't paused
        (the run in progress picks up every decided approval when it pauses)."""
        async with self.session_maker() as session:
            if not await self._claim_paused(session, execution_id):
                return None
            return await self._carry_on(session, execution_id, timeout_seconds)

    async def resume_interrupted(self, execution_id: UUID, timeout_seconds: int = 300,
                                 chat_session_id: Optional[str] = None) -> Optional[ChainExecution]:
        """Continue a chain whose backend process went away. The caller holds its lease."""
        async with self.session_maker() as session:
            await self._log_execution_event(
                session, execution_id, None, "execution_resumed",
                "Execution resumed after the backend restarted", "WARNING"
            )
            await session.commit()
            return await self._carry_on(
                session, execution_id, timeout_seconds, interrupted=True, chat_session_id=chat_session_id
            )

    async def _carry_on(self, session: AsyncSession, execution_id: UUID, timeout_seconds: int,
                        interrupted: bool = False, chat_session_id: Optional[str] = None) -> ChainExecution:
        lease = run_recovery.held(execution_id)
        try:
            execution = (await session.execute(
                select(ChainExecution).where(ChainExecution.id == execution_id)
            )).scalar_one()
            nodes = list((await session.execute(
                select(ChainNode).where(ChainNode.chain_id == execution.chain_id).order_by(ChainNode.order_index)
            )).scalars().all())
            edges = list((await session.execute(
                select(ChainEdge).where(ChainEdge.chain_id == execution.chain_id)
            )).scalars().all())

            while True:
                try:
                    await self._run_execution_logic(
                        session, execution, nodes, edges, execution.input_data, timeout_seconds,
                        resume=not interrupted, interrupted=interrupted,
                    )
                except ChainExecutionError as e:
                    logger.warning(f"Resumed chain execution {execution_id} ended with an error: {e}")
                if execution.status != ChainExecutionStatus.AWAITING_APPROVAL:
                    break
                # Decisions that came in while this resume was running.
                states = (execution.node_results or {}).get('__states__') or {}
                if not await self._decided_awaiting_nodes(session, execution, states):
                    break
                if not await self._claim_paused(session, execution_id):
                    # The resume started by that decision got there first and takes over.
                    return execution
                lease = run_recovery.held(execution_id)
                await session.refresh(execution)
                interrupted = False

            from shared.services.chat_response import post_chat_followup
            await post_chat_followup(session, execution, chat_session_id)
            return execution
        except run_recovery.RunLeaseLost:
            # The chat request ended long ago, so nobody else tells the chat that the run was
            # cancelled. If another process took the run over, that one answers.
            from shared.services.chat_response import post_chat_followup
            await session.refresh(execution)
            if execution.status == ChainExecutionStatus.CANCELLED:
                await post_chat_followup(session, execution, chat_session_id)
            raise
        finally:
            run_recovery.drop(lease)

    def _agent_node_output(self, node: ChainNode, agent: Agent, execution_result) -> Dict[str, Any]:
        """Turn an agent run's result into the node's output (or raise to stop the chain)."""
        logger.info(f"[CHAIN] Agent execution completed. Status: {execution_result.status}")
        logger.debug(f"[CHAIN] Execution result output_data: {execution_result.output_data}")
        
        status_value = str(getattr(execution_result.status, "value", execution_result.status)).lower()

        if status_value == "awaiting_approval":
            approval = (execution_result.output_data or {}).get("approval") or {}
            raise ChainNodeAwaitingApproval(
                f"Agent node {node.node_id} waits for approval of tool {approval.get('tool_name')}",
                node_id=node.node_id,
                approval=approval,
                agent_execution_id=execution_result.execution_id,
            )

        # A run blocked by guardrails stops the chain: nothing from it may flow to the next node.
        if status_value == "blocked":
            raise ChainNodeBlockedError(
                f"Agent node {node.node_id} blocked by guardrails: {execution_result.error_message}",
                node_id=node.node_id,
                guardrails=(execution_result.output_data or {}).get("guardrails"),
            )

        # Check if execution failed
        if status_value != "completed":
            error_output = {
                "error": True,
                "error_message": execution_result.error_message or "Agent execution failed",
                "status": "failed"
            }
            logger.warning(f"[CHAIN] Agent node {node.node_id} failed: {execution_result.error_message}")
            logger.info(f"[CHAIN] Agent node {node.node_id} returning error output: {error_output}")
            return error_output
        
        # Return agent output
        result_data = execution_result.output_data or {}
        logger.debug(f"[CHAIN] Result data after extraction: {result_data}")
        
        # Check if SACP is enabled and parse JSON
        if agent.config.get("use_standard_protocol") or agent.config.get("use_standard_response_format"):
            content = result_data.get("content", "")
            try:
                import json
                import re
                
                json_str = content
                
                # 1. Try to find markdown JSON block
                match = re.search(r"```json\s*(.*?)\s*```", content, re.DOTALL)
                if match:
                    json_str = match.group(1)
                else:
                    # 2. Try to find first { and last }
                    start_idx = content.find('{')
                    end_idx = content.rfind('}')
                    if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
                        json_str = content[start_idx : end_idx + 1]
                
                # 3. Sanitize
                json_str = json_str.strip()
                
                parsed = json.loads(json_str)
                return parsed
            except Exception as e:
                logger.warning(f"Failed to parse SACP JSON response from agent {agent.name}: {e}")
                # Fallback: Wrap in default structure per spec
                return {
                    "thought": "System Note: LLM failed to provide structured JSON output.",
                    "status": "failure",
                    "data": { "raw_output": content },
                    "message": "The LLM returned an invalid response format."
                }
        
        logger.info(f"[CHAIN] Agent node {node.node_id} returning output: {result_data}")
        return result_data
    
    async def _execute_aggregator_node(
        self,
        node: ChainNode,
        input_data: Dict[str, Any],
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Execute an aggregator node (combines multiple inputs)."""
        aggregation_type = (node.config or {}).get('aggregation_type', 'merge')
        
        # Get inputs
        inputs = input_data.get('inputs', [])
        
        if aggregation_type == 'merge':
            # Merge all inputs into one dict
            result = {}
            for item in inputs:
                if isinstance(item, dict):
                    result.update(item)
            return result
        elif aggregation_type == 'concat':
            # Concatenate as list
            return {'aggregated_results': inputs}
        elif aggregation_type == 'first':
            # Take first non-empty result
            for item in inputs:
                if item:
                    return item
            return {}
        else:
            # Default: return as list
            return {'results': inputs}
    
    async def _execute_condition_node(
        self,
        node: ChainNode,
        input_data: Dict[str, Any],
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Execute a condition node (routing logic)."""
        # For now, just pass through
        # In the future, evaluate conditions and modify routing
        return input_data
    
    async def _log_execution_event(
        self,
        session: AsyncSession,
        execution_id: UUID,
        node_id: Optional[str],
        event_type: str,
        message: str,
        level: str = "INFO",
        **kwargs
    ):
        """Log an execution event."""
        log_entry = ChainExecutionLog(
            execution_id=execution_id,
            node_id=node_id,
            event_type=event_type,
            message=message,
            level=level,
            timestamp=datetime.now(timezone.utc),
            log_metadata=kwargs
        )
        session.add(log_entry)
        # Don't commit here - logs will be committed with execution updates
        # to avoid concurrent session operations
    
    async def cancel_execution(
        self,
        session: AsyncSession,
        execution_id: UUID,
        reason: Optional[str] = None,
    ):
        """Cancel an execution that is running or waits for a person. ``reason`` is
        shown with the run and in its chat."""
        from sqlalchemy import update as sa_update
        from shared.services.chat_response import post_chat_followup
        from shared.services.tool_approval import ToolApprovalService

        # Conditional, so that a decision made at the same moment either finds the
        # run cancelled or has it running again, which is then stopped like any other.
        paused = await session.execute(
            sa_update(ChainExecution)
            .where(ChainExecution.id == execution_id)
            .where(ChainExecution.status == ChainExecutionStatus.AWAITING_APPROVAL.value)
            .values(status=ChainExecutionStatus.CANCELLED.value)
            .execution_options(synchronize_session=False)
        )
        was_paused = paused.rowcount == 1
        result = await session.execute(
            select(ChainExecution).where(ChainExecution.id == execution_id).execution_options(populate_existing=True)
        )
        execution = result.scalar_one_or_none()
        
        if not execution:
            raise ValueError(f"Execution {execution_id} not found")
        
        if not was_paused and execution.status != ChainExecutionStatus.RUNNING:
            raise ValueError(f"Execution {execution_id} is not running")
        
        # Without its lease the run stops at its next step and isn't resumed.
        await run_recovery.forget(session, execution_id)
        execution.status = ChainExecutionStatus.CANCELLED
        execution.error_message = reason
        execution.completed_at = datetime.now(timezone.utc)
        if execution.started_at:
            start_dt = execution.started_at
            if start_dt.tzinfo is None:
                start_dt = start_dt.replace(tzinfo=timezone.utc)
            execution.duration_seconds = int((execution.completed_at - start_dt).total_seconds())
        
        await ToolApprovalService(session).close_requests(
            "The workflow run was cancelled", chain_execution_id=execution_id
        )
        await self._log_execution_event(
            session,
            execution_id,
            None,
            "execution_cancelled",
            f"Execution cancelled by user{f': {reason}' if reason else ''}",
            "WARNING"
        )
        await session.commit()
        if was_paused:
            # A chat that said it is waiting; a running chat request answers for itself.
            await post_chat_followup(session, execution)
        
        logger.info(f"Execution {execution_id} cancelled")
