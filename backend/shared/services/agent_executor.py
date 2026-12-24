"""Agent Executor Service for managing agent lifecycle and execution."""

import asyncio
import json
import time
import uuid
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Dict, Any, Optional, List, Callable, Tuple
from contextlib import asynccontextmanager
import logging

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, update
from pydantic import BaseModel, Field

from ..models.agent import Agent, AgentExecution, AgentStatus
from ..models.run_checkpoint import RunCheckpoint
from ..database.connection import AsyncSessionLocal
from .guardrail_pipeline import (
    GuardrailBlocked,
    GuardrailDecision,
    GuardrailPipeline,
    GuardrailPolicy,
    GuardrailStage,
    GuardrailAction,
    build_guardrail_pipeline,
    redact_pii,
    wrap_untrusted,
)

from .agent_runtime import (
    AgentRuntime,
    ToolApprovalRequired,
    build_tool_definitions,
    supports_native_tools,
)
from . import run_recovery
from .llm_providers.azure_openai_provider import AZURE_OPENAI_API_VERSION
from .llm_providers.base import (
    LLMAuthenticationError,
    LLMMessage,
    LLMToolsNotSupportedError,
    LLMValidationError,
)
from .model_router import (
    ModelRoutingConfigError,
    RunBudgetError,
    RunModels,
    WorkflowSpend,
    parse_cost_budget,
    parse_fallback_model,
    parse_token_budget,
)
from .llm_providers.structured_output import (
    OutputSchemaError,
    check_output_schema,
    parse_structured_output,
    repair_instruction,
)
from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode
from ..core.tracing import agent_span
from ..config.settings import get_settings

logger = logging.getLogger(__name__)


class AgentSetupError(ValueError):
    """The agent can't run as it is configured, so trying again won't help."""


class StepTimeoutError(Exception):
    """A workflow step's attempt took longer than the step's timeout."""

    def __init__(self, seconds: float):
        super().__init__(f"The step timed out after {seconds:g} seconds")


def _worth_retrying(error: Exception) -> bool:
    """Whether another attempt at a workflow step could end differently."""
    return not isinstance(error, (AgentSetupError, RunBudgetError, LLMAuthenticationError, LLMValidationError))


def _tools_unsupported_message(model: str, detail: str = "") -> str:
    return (
        f"The model {model} can't call tools, but this agent has tools. "
        "Choose a model with tool calling, or remove the agent's tools."
        + (f" ({detail})" if detail else "")
    )


# No fallback: if the LLM service can't be imported the backend must fail to
# start, not answer every run with a canned stub reply.
from ..services.llm_service import LLMService

try:
    from ..services.memory_manager import MemoryManagerService, create_memory_manager_service
except ImportError as e:
    logger.error(f"Failed to import memory manager: {e}")
    class MemoryManagerService:
        def __init__(self, session, memory_manager=None):
            self.session = session
            self.memory_manager = memory_manager
        async def semantic_search(self, *args, **kwargs): return []
        async def store_memory(self, *args, **kwargs): pass
        async def get_conversation_history(self, *args, **kwargs): return []
        async def get_user_preferences(self, *args, **kwargs): return []
    
    async def create_memory_manager_service(session):
        return MemoryManagerService(session)

from .base import BaseService


class ExecutionStatus(str, Enum):
    """Agent execution status values."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMEOUT = "timeout"
    BLOCKED = "blocked"  # stopped by guardrails
    AWAITING_APPROVAL = "awaiting_approval"  # a tool call waits for a person


SACP_INSTRUCTION = """
### SYSTEM PROTOCOL: RESPONSE FORMAT INSTRUCTIONS
You are a highly organized AI agent integrated into a larger workflow.
CRITICAL: You MUST provide your response in a valid JSON format.
DO NOT include any text outside the JSON block.
DO NOT use markdown code blocks (```json ... ```) unless specifically asked, but the raw response MUST be parseable JSON.

Your response schema is:
{
    "thought": "Your reasoning process here...",
    "status": "success" | "failure" | "clarification_needed",
    "data": {
        "key": "value"
        // Any structured data extracted or generated
    },
    "message": "The final human-readable answer."
}

Example:
{
    "thought": "I need to calculate the sum. 5+5 is 10.",
    "status": "success",
    "data": { "result": 10 },
    "message": "The result is 10."
}
"""

class AgentExecutionContext(BaseModel):
    """Context for agent execution."""
    execution_id: str
    agent_id: str
    session_id: Optional[str] = None
    input_data: Dict[str, Any]
    config: Dict[str, Any]
    started_at: datetime
    timeout_seconds: int = 300
    user_id: Optional[str] = None
    # Set when the run is an agent node of a chain, so an approval can
    # continue the chain.
    chain_execution_id: Optional[str] = None
    chain_node_id: Optional[str] = None
    # Workflow steps: how long one attempt may take (None: no limit), and which attempt this is.
    step_timeout_seconds: Optional[float] = None
    attempt: int = 1
    # The workflow run's shared spend. Not saved with a paused run: the
    # workflow keeps it and passes it in again.
    workflow_spend: Optional[WorkflowSpend] = Field(None, exclude=True)
    
    class Config:
        arbitrary_types_allowed = True


class AgentExecutionResult(BaseModel):
    """Result of agent execution."""
    execution_id: str
    status: ExecutionStatus
    output_data: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    tokens_used: Optional[int] = None
    execution_time_ms: Optional[int] = None
    cost: Optional[float] = None
    completed_at: Optional[datetime] = None


class AgentLifecycleManager:
    """Manager for agent lifecycle operations."""
    
    def __init__(self):
        # Shared state across all service instances
        self.active_executions: Dict[str, AgentExecutionContext] = {}
        self.execution_tasks: Dict[str, asyncio.Task] = {}
        self.cleanup_task: Optional[asyncio.Task] = None
        self.recovery_task: Optional[asyncio.Task] = None
        self.approvals_task: Optional[asyncio.Task] = None
        self.monitoring_enabled = True
    
    def get_executor(self, session: AsyncSession) -> 'AgentExecutorService':
        """Get a new executor instance."""
        return AgentExecutorService(session)
    
    async def start_monitoring(self):
        if self.cleanup_task is None:
            self.cleanup_task = asyncio.create_task(self._monitoring_loop())
            logger.info("Started agent lifecycle monitoring")
        if self.recovery_task is None:
            self.recovery_task = asyncio.create_task(self._recovery_loop())
        if self.approvals_task is None:
            self.approvals_task = asyncio.create_task(self._approvals_loop())
    
    async def stop_monitoring(self):
        if self.cleanup_task:
            self.cleanup_task.cancel()
            try:
                await self.cleanup_task
            except asyncio.CancelledError:
                pass
            self.cleanup_task = None
            logger.info("Stopped agent lifecycle monitoring")
        if self.recovery_task:
            self.recovery_task.cancel()
            try:
                await self.recovery_task
            except asyncio.CancelledError:
                pass
            self.recovery_task = None
        if self.approvals_task:
            self.approvals_task.cancel()
            try:
                await self.approvals_task
            except asyncio.CancelledError:
                pass
            self.approvals_task = None
        try:
            await run_recovery.release_all()
        except Exception as e:
            # Their leases expire instead.
            logger.error(f"Could not release unfinished runs: {e}")

    async def _recovery_loop(self):
        """Keep this process's runs leased and pick up interrupted ones (run_recovery.py)."""
        while self.monitoring_enabled:
            try:
                await run_recovery.heartbeat()
                await run_recovery.recover_interrupted_runs()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.error(f"Error in run recovery loop: {e}")
            await asyncio.sleep(run_recovery.HEARTBEAT_SECONDS)

    async def _approvals_loop(self):
        """Expire overdue approval and input requests, and resume decided runs that were
        never picked up (e.g. the backend restarted)."""
        from . import tool_approval

        while self.monitoring_enabled:
            try:
                await tool_approval.resume_decided_runs()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.error(f"Error in approvals loop: {e}")
            await asyncio.sleep(tool_approval.CHECK_SECONDS)

    async def _monitoring_loop(self):
        while self.monitoring_enabled:
            try:
                async with AsyncSessionLocal() as session:
                    executor = self.get_executor(session)
                    await executor.cleanup_stale_executions(max_age_hours=1)
                    await run_recovery.fail_orphaned_chains(session)
                await asyncio.sleep(1800)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in monitoring loop: {str(e)}")
                await asyncio.sleep(60)

    async def get_system_status(self) -> Dict[str, Any]:
        return {
            "total_active_executions": len(self.active_executions),
            "monitoring_enabled": self.monitoring_enabled,
            "executions": len(self.active_executions)
        }


# Global instance
lifecycle_manager = AgentLifecycleManager()


def memory_enabled_for(config: Dict[str, Any]) -> bool:
    """Whether a run recalls and stores memories.

    `memory_enabled` in the config wins; otherwise the agent page's
    "Context Memory Enabled" switch (capabilities.context_memory_enabled);
    on by default.
    """
    config = config or {}
    if "memory_enabled" in config:
        return bool(config["memory_enabled"])
    capabilities = config.get("capabilities")
    if isinstance(capabilities, dict) and "context_memory_enabled" in capabilities:
        return bool(capabilities["context_memory_enabled"])
    return True


class AgentExecutorService(BaseService):
    """Service for executing agents with lifecycle management."""

    # Saves the current run's progress (run_recovery.py); None if it isn't durable.
    _checkpointer: Optional[run_recovery.AgentCheckpointer] = None
    # The running attempt's time limit and model calls.
    _deadline: Optional[asyncio.Timeout] = None
    _llm: Optional[RunModels] = None

    def __init__(self, session: AsyncSession):
        super().__init__(session=session, model_class=AgentExecution)
        # Access shared state from singleton
        self.lifecycle = lifecycle_manager
        self.llm_service = LLMService()
        self.memory_service = None
        # Built lazily so a misconfigured guardrail blocks the run instead of the service.
        self._guardrails: Optional[GuardrailPipeline] = None
        
    async def start_agent_execution(
        self,
        agent_id: str,
        input_data: Dict[str, Any],
        session_id: Optional[str] = None,
        timeout_seconds: int = 300,
        created_by: Optional[str] = None
    ) -> str:
        """Start agent execution asynchronously."""
        agent = await self._get_agent(agent_id)
        if not agent or agent.is_deleted:
            raise ValueError(f"Agent {agent_id} not found")
        
        if agent.status != AgentStatus.ACTIVE:
            raise ValueError(f"Agent {agent_id} is not active")
        
        execution_id = str(uuid.uuid4())
        execution_record = AgentExecution(
            id=execution_id,
            agent_id=agent_id,
            session_id=session_id,
            input_data=input_data,
            status=ExecutionStatus.RUNNING.value,
            started_at=datetime.utcnow(),
            created_by=created_by
        )
        
        context = AgentExecutionContext(
            execution_id=execution_id,
            agent_id=agent_id,
            session_id=session_id,
            input_data=input_data,
            config=agent.config or {},
            started_at=datetime.utcnow(),
            timeout_seconds=timeout_seconds,
            user_id=str(created_by) if created_by else None
        )

        self.session.add(execution_record)
        await run_recovery.begin(self.session, execution_id, run_recovery.KIND_AGENT, {
            "mode": "start", "context": context.model_dump(mode="json"),
        })
        await self.session.commit()
        
        self.lifecycle.active_executions[execution_id] = context
        
        # Start execution task
        # We must create a wrapper that handles its own session
        task = asyncio.create_task(self._execute_agent_background(context))
        self.lifecycle.execution_tasks[execution_id] = task
        
        logger.info(f"Started agent execution {execution_id}")
        return execution_id
    
    async def execute_agent(
        self,
        agent_id: str,
        input_data: Dict[str, Any],
        config: Optional[Dict[str, Any]] = None,
        user_id: Optional[str] = None,
        chain_execution_id: Optional[str] = None,
        chain_node_id: Optional[str] = None,
        workflow_spend: Optional[WorkflowSpend] = None,
        step_timeout_seconds: Optional[float] = None,
    ) -> AgentExecutionResult:
        """Execute agent synchronously/inline and return result.

        The result may be AWAITING_APPROVAL: a tool call waits for a person,
        and the run continues in the background once they decide.
        """
        execution_id = str(uuid.uuid4())
        context = AgentExecutionContext(
            execution_id=execution_id,
            agent_id=agent_id,
            input_data=input_data,
            config=config or {},
            started_at=datetime.utcnow(),
            user_id=user_id,
            chain_execution_id=chain_execution_id,
            chain_node_id=chain_node_id,
            workflow_spend=workflow_spend,
            step_timeout_seconds=step_timeout_seconds,
        )
        
        # Track it
        self.lifecycle.active_executions[execution_id] = context
        # Only workflow steps: a caller waiting for the answer is gone after a restart.
        self._checkpointer = run_recovery.AgentCheckpointer.for_run(context) if chain_execution_id else None
        
        try:
            # Create memory service if needed
            if self.memory_service is None:
                self.memory_service = await self._create_memory_service(self.session)
                    
            # Execute logic inline
            return await self._execute_agent_logic(context)
        finally:
            self._cleanup_execution(execution_id)

    async def stop_agent_execution(self, execution_id: str) -> bool:
        """Stop a run that is in progress or waits for a tool approval. False if it does neither.

        A workflow's step can't end alone, because the next steps need its answer: stopping
        it cancels the workflow run.
        """
        step = await self.workflow_step(execution_id)
        if step is not None:
            return await self._stop_workflow_step(execution_id, *step)
        if execution_id not in self.lifecycle.active_executions:
            return await self._stop_paused_execution(execution_id)
            
        if execution_id in self.lifecycle.execution_tasks:
            task = self.lifecycle.execution_tasks[execution_id]
            if not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
        
        await run_recovery.forget(self.session, execution_id)
        await self._update_execution_status(execution_id, ExecutionStatus.CANCELLED)
        self._cleanup_execution(execution_id)
        return True

    async def workflow_step(self, execution_id: str) -> Optional[Tuple[str, Optional[str]]]:
        """The workflow run and node id of an unfinished run that is a workflow's step, else None."""
        from ..models.tool_approval import ToolApproval

        context = self.lifecycle.active_executions.get(execution_id)
        if context is not None:
            return (context.chain_execution_id, context.chain_node_id) if context.chain_execution_id else None
        # In another backend process. A step that has ended keeps its checkpoint until the workflow ends.
        checkpoint = await self.session.get(RunCheckpoint, uuid.UUID(execution_id), populate_existing=True)
        if checkpoint is not None and checkpoint.chain_execution_id and (checkpoint.state or {}).get("mode") != "done":
            return str(checkpoint.chain_execution_id), checkpoint.chain_node_id
        waiting = (await self.session.execute(
            select(ToolApproval.chain_execution_id, ToolApproval.chain_node_id)
            .join(AgentExecution, AgentExecution.id == uuid.UUID(execution_id))
            .where(ToolApproval.agent_execution_id == execution_id, ToolApproval.chain_execution_id.is_not(None))
            .where(AgentExecution.status == ExecutionStatus.AWAITING_APPROVAL.value)
            .limit(1)
        )).first()
        return (str(waiting[0]), waiting[1]) if waiting else None

    async def _stop_workflow_step(self, execution_id: str, chain_execution_id: str, node_id: Optional[str]) -> bool:
        from ..models.chain import ChainExecution, ChainNode
        from .chain_orchestrator import ChainOrchestratorService

        label = await self.session.scalar(
            select(ChainNode.label)
            .join(ChainExecution, ChainExecution.chain_id == ChainNode.chain_id)
            .where(ChainExecution.id == uuid.UUID(chain_execution_id), ChainNode.node_id == node_id)
        )
        try:
            await ChainOrchestratorService().cancel_execution(
                self.session, uuid.UUID(chain_execution_id),
                reason=f"The step {label or node_id} was stopped, so the workflow stopped.",
            )
        except ValueError:
            return False  # the workflow run ended meanwhile
        # Only steps that waited for an approval have a row.
        await self.session.execute(
            update(AgentExecution)
            .where(AgentExecution.id == uuid.UUID(execution_id))
            .where(AgentExecution.status == ExecutionStatus.RUNNING.value)
            .values(status=ExecutionStatus.CANCELLED.value, completed_at=datetime.utcnow())
            .execution_options(synchronize_session=False)
        )
        await self.session.commit()
        return True

    async def _stop_paused_execution(self, execution_id: str) -> bool:
        """Cancel a run that waits for a tool approval. False if it doesn't."""
        from .tool_approval import ToolApprovalService

        stopped = await self.session.execute(
            update(AgentExecution)
            .where(AgentExecution.id == execution_id)
            .where(AgentExecution.status == ExecutionStatus.AWAITING_APPROVAL.value)
            .values(status=ExecutionStatus.CANCELLED.value, completed_at=datetime.utcnow())
            .execution_options(synchronize_session=False)
        )
        if stopped.rowcount == 1:
            await ToolApprovalService(self.session).close_requests(
                "The agent run was stopped", agent_execution_id=execution_id
            )
        await self.session.commit()
        return stopped.rowcount == 1

    async def restart_agent_execution(self, execution_id: str, restarted_by: Optional[str] = None) -> Optional[str]:
        """Run the same input again as ``restarted_by``. The new run belongs to them, not to
        whoever started the first one: it decides whose documents are searched and who may
        not approve its tool calls when self-approval is off."""
        execution = await self.get_by_id(execution_id)
        if not execution:
            return None
            
        if await self.workflow_step(execution_id) is not None:
            raise ValueError("This run is a step of a workflow run that hasn't ended. Stop the workflow run first")
        if execution_id in self.lifecycle.active_executions:
            await self.stop_agent_execution(execution_id)
            
        return await self.start_agent_execution(
            agent_id=str(execution.agent_id),
            input_data=execution.input_data,
            session_id=execution.session_id,
            created_by=restarted_by
        )

    async def get_execution_status(self, execution_id: str) -> Optional[Dict[str, Any]]:
        execution = await self.get_by_id(execution_id)
        if not execution:
            return None
            
        is_active = execution_id in self.lifecycle.active_executions
        context = self.lifecycle.active_executions.get(execution_id)
        
        result = {
            "execution_id": execution_id,
            "agent_id": execution.agent_id,
            "status": execution.status,
            "output_data": execution.output_data,
            "started_at": execution.started_at.isoformat() if execution.started_at else None,
            "completed_at": execution.completed_at.isoformat() if execution.completed_at else None,
            "execution_time_ms": execution.execution_time_ms,
            "tokens_used": execution.tokens_used,
            "cost": execution.cost,
            "error_message": execution.error_message,
            "is_active": is_active,
            "progress": self._get_execution_progress(context) if context else None
        }
        logger.debug(f"Returning execution status for {execution_id}: status={result['status']}, has_output={result['output_data'] is not None}")
        return result

    async def list_active_executions(self) -> List[Dict[str, Any]]:
        active_list = []
        for execution_id, context in self.lifecycle.active_executions.items():
            execution = await self.get_by_id(execution_id)
            if execution:
                active_list.append({
                    "execution_id": execution_id,
                    "agent_id": context.agent_id,
                    "status": execution.status,
                    "started_at": context.started_at.isoformat(),
                    "progress": self._get_execution_progress(context)
                })
        return active_list

    async def cleanup_stale_executions(self, max_age_hours: int = 24) -> int:
        cutoff = datetime.utcnow() - timedelta(hours=max_age_hours)
        stmt = select(AgentExecution).where(
            and_(
                AgentExecution.status.in_([ExecutionStatus.RUNNING.value, ExecutionStatus.PENDING.value]),
                AgentExecution.started_at < cutoff,
                # Runs with a checkpoint are in progress or will be resumed.
                AgentExecution.id.not_in(select(RunCheckpoint.run_id)),
            )
        )
        result = await self.session.execute(stmt)
        stale = result.scalars().all()
        
        cleaned = 0
        for ex in stale:
            ex.status = ExecutionStatus.TIMEOUT.value
            ex.error_message = f"Timed out after {max_age_hours} hours"
            ex.completed_at = datetime.utcnow()
            if ex.id in self.lifecycle.active_executions:
                self._cleanup_execution(ex.id)
            cleaned += 1
        
        await self.session.commit()
        return cleaned

    async def _execute_agent_background(self, context: AgentExecutionContext):
        """Wrapper to run execution with a fresh session."""
        logger.info(f"[EXEC-BG] Starting background execution for {context.execution_id}")
        lease = run_recovery.held(context.execution_id)
        if lease is not None:
            lease.task = asyncio.current_task()
        try:
            async with AsyncSessionLocal() as session:
                logger.debug(f"[EXEC-BG] Created new session for execution {context.execution_id}")
                # Create a fresh executor instance for the background task
                # this avoids "another operation in progress" errors by not sharing sessions
                executor = AgentExecutorService(session)
                logger.debug(f"[EXEC-BG] Creating memory service for execution {context.execution_id}")
                executor._checkpointer = run_recovery.AgentCheckpointer.for_run(context)
                executor.memory_service = await self._create_memory_service(session)
                logger.debug(f"[EXEC-BG] Memory service created, executing logic for {context.execution_id}")
                await executor._execute_agent_logic(context)
                logger.info(f"[EXEC-BG] Background execution completed for {context.execution_id}")
        except run_recovery.RunLeaseLost as e:
            logger.info(f"[EXEC-BG] {e}")
        except Exception as e:
            logger.error(f"[EXEC-BG] Background execution failed for {context.execution_id}: {e}", exc_info=True)
        finally:
            run_recovery.drop(lease)

    async def _execute_agent_logic(
        self, context: AgentExecutionContext, resume_state: Optional[Dict[str, Any]] = None
    ) -> AgentExecutionResult:
        """Run the agent inside an ``invoke_agent`` trace span.

        With ``resume_state`` (from a tool approval, or an interrupted run) a
        native tool loop carries on from its checkpoint. Runs paused by a version that still had the
        prompt-based tool picker have no checkpoint and start again from the top;
        the decided call is then answered from its record (ToolGate).
        """
        with agent_span(context.agent_id, None, context.execution_id, session_id=context.session_id) as span:
            result = await self._run_within_deadline(context, resume_state)
            status = getattr(result.status, "value", result.status)
            span.set_attribute("app.execution.status", str(status))
            if result.tokens_used:
                span.set_attribute("app.usage.total_tokens", result.tokens_used)
            if result.status not in (ExecutionStatus.COMPLETED, ExecutionStatus.AWAITING_APPROVAL):
                span.set_attribute("error.type", str(status))
                span.set_status(Status(StatusCode.ERROR, (result.error_message or str(status))[:200]))
            return result

    async def _run_within_deadline(self, context: AgentExecutionContext,
                                   resume_state: Optional[Dict[str, Any]]) -> AgentExecutionResult:
        """Run the agent, for at most ``context.step_timeout_seconds``. A run that takes longer fails."""
        start_time = time.time()
        self._llm = None
        try:
            async with asyncio.timeout(context.step_timeout_seconds) as self._deadline:
                if resume_state and resume_state.get("mode") == "native":
                    return await self._resume_native_traced(context, resume_state)
                return await self._execute_agent_logic_traced(context, spent=(resume_state or {}).get("spent"))
        except TimeoutError:
            # Only the deadline gets here: the run handles its own timeouts.
            error = StepTimeoutError(context.step_timeout_seconds)
        finally:
            self._deadline = None
        try:
            return await self._failed_result(context, start_time, error, llm=self._llm)
        except run_recovery.RunLeaseLost:
            raise
        except Exception as e:
            # It was cut off in the middle of a database call, which spoils the transaction.
            logger.warning(f"[EXEC-LOGIC] Rolling back timed out execution {context.execution_id}: {e}")
            await self.session.rollback()
            return await self._failed_result(context, start_time, error, llm=self._llm)

    def _stop_clock(self) -> None:
        """The outcome is known and about to be saved, which a timeout must not cut off."""
        if self._deadline is not None and not self._deadline.expired():
            self._deadline.reschedule(None)

    async def _execute_agent_logic_traced(self, context: AgentExecutionContext,
                                          spent: Optional[Dict[str, Any]] = None) -> AgentExecutionResult:
        logger.info(f"[EXEC-LOGIC] Starting execution logic for {context.execution_id}")
        start_time = time.time()
        llm: Optional[RunModels] = None
        try:
            logger.debug(f"[EXEC-LOGIC] Fetching agent {context.agent_id}")
            agent = await self._get_agent(context.agent_id)
            if not agent:
                raise AgentSetupError(f"Agent {context.agent_id} not found")
            logger.debug(f"[EXEC-LOGIC] Agent {context.agent_id} found: {agent.name}")
            current_span = trace.get_current_span()
            current_span.update_name(f"invoke_agent {agent.name}")
            current_span.set_attribute("gen_ai.agent.name", agent.name)

            # --- Guardrails: mandatory, fail closed -----------------------------
            guardrails = self._get_guardrails()
            policy = GuardrailPolicy.from_agent_config(agent.config, self._default_pii_mode())
            audit_ctx = self._guardrail_audit_context(context)

            user_content, chat_history = self._extract_user_input(context.input_data)

            # Input guardrail: runs before retrieval, tools or any model call.
            input_decision = await guardrails.enforce(
                user_content, GuardrailStage.INPUT, policy, "user_message", audit_ctx
            )
            user_content = input_decision.text
            policy.user_prompt = user_content
            chat_history = await self._screen_chat_history(guardrails, policy, chat_history, audit_ctx)

            # RAG Context Retrieval
            rag_context_str = ""
            rag_results = []
            if context.user_id:
                try:
                    # Import here to avoid circular dependencies
                    from .rag_service import RAGService
                    # Use a new session for RAG service to ensure thread safety if needed, or reuse current
                    # Since we are in _execute_agent_logic (async), self.session is active.
                    
                    # Ensure memory_manager is passed correctly
                    memory_manager = None
                    if self.memory_service and hasattr(self.memory_service, 'memory_manager'):
                        memory_manager = self.memory_service.memory_manager
                        
                    rag_service = RAGService(self.session, memory_manager)
                    
                    query_text = user_content

                    if query_text:
                        # Convert string UUIDs to UUID objects if necessary
                        owner_uuid = uuid.UUID(context.user_id)
                        agent_uuid = uuid.UUID(context.agent_id)
                        
                        rag_results = await rag_service.query(
                            query_text=query_text,
                            owner_id=owner_uuid,
                            limit=5,
                            agent_id=agent_uuid
                        ) or []
                        logger.info(f"[EXEC-LOGIC] Retrieved {len(rag_results)} RAG items for execution {context.execution_id}")
                except Exception as e:
                    logger.error(f"[EXEC-LOGIC] Error retrieving RAG context: {e}")
                    rag_results = []

            # Context guardrail: retrieved documents are untrusted data.
            if rag_results:
                rag_entries = []
                for item in rag_results:
                    source_name = item.get('metadata', {}).get('source_name', 'Unknown Source')
                    rag_entries.append(f"Source: {source_name}\nContent: {item.get('content', '')}")
                rag_entries = await self._screen_context(guardrails, policy, rag_entries, "rag_document", audit_ctx)
                rag_context_str = "\n\n".join(rag_entries)

            # Guardrails, Memory... (Simplified logic for brevity but preserving key flows)
            memory_context = []
            memory_enabled = memory_enabled_for(context.config)
            logger.debug(f"[EXEC-LOGIC] Memory enabled: {memory_enabled}")
            
            if memory_enabled:
                if self.memory_service is not None:
                    logger.debug(f"[EXEC-LOGIC] Performing semantic search for execution {context.execution_id}")
                    try:
                        memory_results = await self.memory_service.semantic_search(
                            agent_id=context.agent_id,
                            query=user_content,
                            limit=5
                        )
                        memory_context = [res.content for res in memory_results]
                        logger.debug(f"[EXEC-LOGIC] Retrieved {len(memory_context)} memory items")
                    except Exception as e:
                        logger.error(f"[EXEC-LOGIC] Memory search failed: {e}")
                        # Continue without memory if it fails
                else:
                    logger.warning(f"[EXEC-LOGIC] Memory enabled but memory_service is None for execution {context.execution_id}")

            # Context guardrail: stored memories are untrusted data too.
            if memory_context:
                memory_context = await self._screen_context(
                    guardrails, policy, [str(m) for m in memory_context], "memory", audit_ctx
                )

            logger.debug(f"[EXEC-LOGIC] Preparing messages for execution {context.execution_id}")
            
            agent_config, custom_creds, raw_provider = await self._resolve_model(agent, context)
            llm = await self._run_models(agent, context, agent_config)
            if spent:
                llm.add_spent(spent)  # by earlier attempts at this step

            # Check if agent has tools configured
            available_tools = agent.available_tools or []
            if available_tools and not supports_native_tools(raw_provider):
                raise AgentSetupError(_tools_unsupported_message(f"{raw_provider}/{agent_config.model}"))
            # Tools marked requires_approval pause the run (see tool_approval.py).
            gate = await self._tool_gate(context) if available_tools else None

            logger.info(f"[EXEC-LOGIC] Generating the response for {context.execution_id}")
            
            system_prompt = agent.system_prompt or "You are a helpful assistant."
            
            # Inject RAG Context (screened, and marked as untrusted data)
            if rag_context_str:
                system_prompt += wrap_untrusted(
                    "RELEVANT KNOWLEDGE BASE CONTEXT",
                    "Use the following information to answer the user's request if relevant.\n\n" + rag_context_str,
                )

            if memory_context:
                system_prompt += wrap_untrusted("CONTEXT FROM MEMORY", "\n".join(memory_context))
            
            # Inject Success/Failure Criteria
            success_criteria = agent.config.get("success_criteria")
            failure_criteria = agent.config.get("failure_criteria")
            
            if success_criteria or failure_criteria:
                 system_prompt += "\n\n### EVALUATION CRITERIA\n"
                 if success_criteria:
                     system_prompt += f"SUCCESS CRITERIA:\n{success_criteria}\n\n"
                     system_prompt += "If the success criteria are met, set the 'status' field in your JSON response to 'success'.\n"
                 if failure_criteria:
                     system_prompt += f"FAILURE CRITERIA:\n{failure_criteria}\n\n"
                     system_prompt += "If the failure criteria are met, set the 'status' field in your JSON response to 'failure'.\n"

            output_schema = agent_config.output_schema
            if output_schema:
                # Structured output replaces the SACP envelope: the answer is the
                # schema's JSON. The schema also goes to the provider's own
                # JSON-schema mode (structured_output.py); saying it here helps
                # models and servers that ignore that mode.
                system_prompt += (
                    "\n\n### RESPONSE FORMAT\nAnswer with only a JSON value that matches this "
                    "JSON Schema, with no other text:\n" + json.dumps(output_schema)
                )
            # Inject Standard Agent Communication Protocol if enabled
            elif agent.config.get("use_standard_protocol") or agent.config.get("use_standard_response_format") or success_criteria or failure_criteria:
                system_prompt += f"\n\n{SACP_INSTRUCTION}"

            def build_messages(prompt: str) -> List[Dict[str, Any]]:
                built = [{"role": "system", "content": prompt}]
                for hist_msg in chat_history:
                    if isinstance(hist_msg, dict) and "role" in hist_msg and "content" in hist_msg:
                        built.append({"role": hist_msg["role"], "content": hist_msg["content"]})
                built.append({"role": "user", "content": user_content})
                return built

            logger.info(f"[EXEC-LOGIC] Calling LLM service for execution {context.execution_id} (timeout: {context.timeout_seconds}s)")
            
            native_usage = None
            tool_executions = []
            if available_tools:
                loop_result = await asyncio.wait_for(
                    self._run_native_tool_loop(
                        build_messages(system_prompt), available_tools, agent_config, custom_creds,
                        context, guardrails, policy, audit_ctx, get_settings().agent_runtime, gate=gate, llm=llm,
                        user_content=user_content,
                    ),
                    timeout=context.timeout_seconds
                )
                if loop_result.paused:
                    return await self._pause_for_approval(context, start_time, loop_result.paused.request, {
                        "mode": "native",
                        "loop": loop_result.paused.checkpoint,
                        "user_content": user_content,
                        "spent": llm.spent(),
                    })
                llm_response = loop_result.response
                native_usage = loop_result.usage
                tool_executions = loop_result.tool_executions
            else:
                llm_response = await asyncio.wait_for(
                    llm.generate_response(build_messages(system_prompt), agent_config, stream=False, credentials=custom_creds),
                    timeout=context.timeout_seconds
                )
            logger.info(f"[EXEC-LOGIC] LLM response received for execution {context.execution_id}")

            repair_tokens = 0
            if output_schema:
                llm_response, repair_tokens = await self._ensure_structured_output(
                    llm_response, build_messages(system_prompt), agent_config, custom_creds, context, llm=llm,
                )

            return await self._finish_run(
                context, start_time, guardrails, policy, audit_ctx, user_content, llm_response,
                native_usage, repair_tokens, tool_executions,
                output_schema=output_schema, llm=llm,
            )

        except run_recovery.RunLeaseLost:
            raise  # not our run any more: leave its status alone
        except GuardrailBlocked as e:
            return await self._blocked_result(context, start_time, e, llm=llm)

        except Exception as e:
            return await self._failed_result(context, start_time, e, llm=llm)
        finally:
            logger.debug(f"[EXEC-LOGIC] Cleaning up execution {context.execution_id}")
            self._cleanup_execution(context.execution_id)
            logger.debug(f"[EXEC-LOGIC] Cleanup completed for execution {context.execution_id}")

    @staticmethod
    async def _create_memory_service(session: AsyncSession):
        """Memory is optional: if its backend (e.g. the embedding service) is unreachable,
        the run continues without memory instead of failing."""
        try:
            return await create_memory_manager_service(session)
        except Exception as e:
            logger.error(f"Memory service unavailable, running without memory: {e}")
            return None

    async def _resolve_model(self, agent: Agent, context: AgentExecutionContext):
        """Model settings and credentials for a run: (agent_config, credentials, provider)."""
        # Create agent config from agent.config dict, effectively handling overrides from context.config
        from ..models.agent import AgentConfig, LLMProvider
        
        # Base config from agent definition
        base_config = agent.config or {}
        # Override with context config (runtime overrides)
        merged_config = {**base_config, **context.config}
        
        raw_provider = merged_config.get("llm_provider", "ollama")
        # Defensive check: if frontend for some reason sent "unknown", fallback to "ollama"
        if raw_provider == "unknown":
            raw_provider = "ollama"
            
        agent_config = AgentConfig(
            name=agent.name,
            model=merged_config.get("model_name", "llama3.2:latest"),
            temperature=merged_config.get("temperature", 0.7),
            max_tokens=merged_config.get("max_tokens", 2000),
            llm_provider=raw_provider,
            output_schema=self._output_schema(base_config, context.config),
            output_schema_name=merged_config.get("output_schema_name") or agent.name,
        )

        custom_creds = await self._model_credentials(raw_provider, agent_config.model)
        return agent_config, custom_creds, raw_provider

    async def _run_models(self, agent: Agent, context: AgentExecutionContext, agent_config) -> RunModels:
        """The run's model calls, with the agent's fallback model and budgets (model_router.py).

        A workflow node's config overrides the agent's, as for the model itself.
        """
        merged_config = {**(agent.config or {}), **(context.config or {})}
        try:
            fallback = parse_fallback_model(merged_config.get("fallback_model"))
            token_budget = parse_token_budget(merged_config.get("max_total_tokens"))
            cost_budget = parse_cost_budget(merged_config.get("max_cost_usd"))
        except ModelRoutingConfigError as e:
            raise AgentSetupError(f"Agent model settings are invalid: {e}") from e
        fallback_config = fallback_creds = None
        if fallback is not None:
            fallback_config = agent_config.model_copy(update={
                "model": fallback.model_name, "llm_provider": fallback.llm_provider,
            })
            fallback_creds = await self._model_credentials(fallback.llm_provider, fallback.model_name)
        self._llm = RunModels(self.llm_service, fallback_config, fallback_creds,
                              max_total_tokens=token_budget, max_cost_usd=cost_budget,
                              workflow_spend=context.workflow_spend)
        return self._llm

    async def _model_credentials(self, raw_provider: str, model_name: str) -> Optional[Dict[str, Any]]:
        """Credentials for a configured LLM model (matched by provider and name), or None."""
        # Fetch LLM Model for credentials (always do this if possible)
        custom_creds = None
        try:
            from ..services.llm_model import LLMModelService
            model_service = LLMModelService(self.session)
            llm_models = await model_service.list_llm_models()
            
            logger.info(f"[EXEC-LOGIC] Looking for model with provider='{raw_provider}' and name='{model_name}'")
            logger.info(f"[EXEC-LOGIC] Available models: {[(m.provider, m.name, m.id) for m in llm_models]}")
            
            # Normalize provider name for matching (handle display names like "Google Gemini" -> "google")
            def normalize_provider(provider_str: str) -> str:
                """Normalize provider name to match enum values."""
                provider_lower = provider_str.lower().strip()
                # Map common variations to canonical names
                if 'google' in provider_lower or 'gemini' in provider_lower:
                    return 'google'
                elif 'openai' in provider_lower:
                    return 'openai'
                elif 'anthropic' in provider_lower or 'claude' in provider_lower:
                    return 'anthropic'
                elif 'azure' in provider_lower:
                    return 'azure-openai'
                elif 'ollama' in provider_lower:
                    return 'ollama'
                return provider_lower
            
            normalized_target_provider = normalize_provider(raw_provider)
            
            # Find matching model by normalized provider and name (case insensitive)
            target_model = next((m for m in llm_models 
                               if normalize_provider(m.provider) == normalized_target_provider 
                               and m.name.strip().lower() == model_name.strip().lower()), None)
            
            # If exact match fails, try partial match for model name?
            if not target_model:
                 target_model = next((m for m in llm_models 
                               if normalize_provider(m.provider) == normalized_target_provider 
                               and model_name.strip().lower() in m.name.strip().lower()), None)
            
            if target_model:
                logger.info(f"[EXEC-LOGIC] Found matching model: {target_model.name} (provider: {target_model.provider}, id: {target_model.id})")
                custom_creds = {}
                if target_model.api_key:
                    custom_creds["api_key"] = target_model.api_key
                    logger.info(f"[EXEC-LOGIC] Using API key from model {target_model.id}")
                if target_model.api_base:
                    # Handle Ollama connection - prioritize internal networking if available
                    base_url = target_model.api_base
                    # Only apply to Ollama provider
                    if raw_provider.lower() == "ollama":
                        import os
                        env_ollama_url = os.environ.get("OLLAMA_BASE_URL")
                        # If we are in Docker and the DB says localhost, switch to the internal service
                        if base_url and ("localhost" in base_url or "127.0.0.1" in base_url) and env_ollama_url:
                            base_url = env_ollama_url
                            logger.info(f"[EXEC-LOGIC] Switched Ollama URL from localhost to {base_url}")
                    
                    custom_creds["base_url"] = base_url
                
                # Handle specific credential keys for different providers
                if raw_provider.lower() == "openai" and target_model.api_key:
                    custom_creds = {"api_key": target_model.api_key}
                    if target_model.api_base:
                        custom_creds["base_url"] = target_model.api_base
                elif raw_provider.lower() == "anthropic" and target_model.api_key:
                    custom_creds = {"api_key": target_model.api_key}
                elif raw_provider.lower() == "google" and target_model.api_key:
                    custom_creds = {"api_key": target_model.api_key}
                    logger.info(f"[EXEC-LOGIC] Set Google API key from model")
                    if target_model.api_base:
                        custom_creds["base_url"] = target_model.api_base
                elif raw_provider.lower() == "azure-openai" and target_model.api_key:
                    custom_creds = {
                        "api_key": target_model.api_key,
                        "endpoint": target_model.api_base,
                        "api_version": AZURE_OPENAI_API_VERSION
                    }
            else:
                logger.warning(f"[EXEC-LOGIC] No matching model found for provider='{raw_provider}' name='{model_name}'. Available: {[(m.provider, m.name) for m in llm_models]}")
        except Exception as e:
            logger.error(f"[EXEC-LOGIC] Failed to fetch model credentials: {e}", exc_info=True)
        return custom_creds

    @staticmethod
    def _output_schema(agent_config: Dict[str, Any], run_config: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """The run's structured-output schema, or None.

        A schema in the run config (a workflow node's ``output_schema``) wins.
        Workflow nodes had prompt-only schemas before, so one the providers
        can't take is ignored with a warning (the node still adds it to the
        prompt). An unusable schema on the agent itself fails the run.
        """
        node_schema = (run_config or {}).get("output_schema")
        if node_schema:
            try:
                return check_output_schema(node_schema)
            except OutputSchemaError as e:
                logger.warning(f"[EXEC-LOGIC] Ignoring workflow node output_schema for structured output: {e}")
        schema = (agent_config or {}).get("output_schema")
        if not schema:
            return None
        try:
            return check_output_schema(schema)
        except OutputSchemaError as e:
            raise AgentSetupError(f"Agent output_schema is invalid: {e}") from e

    async def _ensure_structured_output(self, llm_response, messages, agent_config, credentials, context, llm=None):
        """Check the answer against the agent's output_schema; ask once more if it doesn't match.

        Returns (response, extra tokens). Raises ValueError if the second answer
        doesn't match either, so the run fails instead of passing bad data on.
        """
        schema = agent_config.output_schema
        _, error = parse_structured_output(llm_response.content, schema)
        if error is None:
            return llm_response, 0
        logger.warning(f"[EXEC-LOGIC] Answer for {context.execution_id} doesn't match output_schema ({error}); asking again")
        retry_messages = [
            *messages,
            {"role": "assistant", "content": llm_response.content or ""},
            {"role": "user", "content": repair_instruction(error)},
        ]
        retry = await asyncio.wait_for(
            (llm or self.llm_service).generate_response(retry_messages, agent_config, stream=False, credentials=credentials),
            timeout=context.timeout_seconds,
        )
        extra_tokens = retry.usage.total_tokens if retry.usage else 0
        _, error = parse_structured_output(retry.content, schema)
        if error is not None:
            raise ValueError(f"The model's answer does not match the agent's output_schema: {error}")
        return retry, extra_tokens

    # --- Finishing a run ------------------------------------------------------

    async def _finish_run(self, context, start_time, guardrails, policy, audit_ctx, user_content,
                          llm_response, native_usage, repair_tokens, tool_executions,
                          output_schema: Optional[Dict[str, Any]] = None,
                          llm: Optional[RunModels] = None) -> AgentExecutionResult:
        """Output guardrail, memory, and the COMPLETED result."""
        # Output guardrail: before the answer is returned or stored.
        output_decision = await guardrails.enforce(
            llm_response.content or "", GuardrailStage.OUTPUT, policy, "model_response", audit_ctx
        )
        response_content = output_decision.text

        structured_fields: Dict[str, Any] = {}
        if output_schema:
            # Parse what passed the output guardrail, so redactions apply to the data too.
            structured, error = parse_structured_output(response_content, output_schema)
            if error is None:
                structured_fields["structured"] = structured
            else:
                structured_fields["structured_error"] = f"Answer changed by the output guardrail: {error}"

        if memory_enabled_for(context.config) and context.session_id and self.memory_service is not None:
            await self.memory_service.store_memory(
                agent_id=context.agent_id,
                content=f"InOut: {user_content} -> {response_content}",
                session_id=context.session_id,
                metadata={"execution_id": context.execution_id}
            )

        execution_time_ms = int((time.time() - start_time) * 1000)
        if native_usage is not None:
            answer_tokens = native_usage.total_tokens
        else:
            answer_tokens = llm_response.usage.total_tokens if llm_response.usage else 0
        total_tokens_used = answer_tokens + repair_tokens
        if llm is not None and context.attempt > 1:
            total_tokens_used = llm.used_tokens  # with the attempts before this one
        logger.info(f"[EXEC-LOGIC] Token usage - answer: {answer_tokens}, schema repair: {repair_tokens}, total: {total_tokens_used}")

        result = AgentExecutionResult(
            execution_id=context.execution_id,
            status=ExecutionStatus.COMPLETED,
            output_data={
                "content": response_content,
                "model": llm_response.model,
                **({"tool_calls": [
                    {"tool": t["tool"], "parameters": t["parameters"],
                     "status": (t.get("result") or {}).get("status"), "withheld": t.get("withheld", False)}
                    for t in tool_executions
                ]} if tool_executions else {}),
                **structured_fields,
                **({"model_fallback": llm.fallback} if llm is not None and llm.fallback else {}),
            },
            tokens_used=total_tokens_used,
            execution_time_ms=execution_time_ms,
            cost=llm.used_cost if llm is not None else None,
            completed_at=datetime.utcnow()
        )
        await self._update_execution_result(result)
        logger.info(f"[EXEC-LOGIC] Execution {context.execution_id} completed successfully in {execution_time_ms}ms")
        return result

    async def _blocked_result(self, context, start_time, e: GuardrailBlocked, llm=None) -> AgentExecutionResult:
        logger.warning(f"[EXEC-LOGIC] Execution {context.execution_id} blocked: {e}")
        result = AgentExecutionResult(
            execution_id=context.execution_id,
            status=ExecutionStatus.BLOCKED,
            output_data={"blocked": True, "guardrails": e.decision.to_dict()},
            error_message=str(e),
            # Calls made before the block were paid for.
            tokens_used=llm.used_tokens if llm is not None and llm.used_tokens else None,
            cost=llm.used_cost if llm is not None and llm.used_tokens else None,
            execution_time_ms=int((time.time() - start_time) * 1000),
            completed_at=datetime.utcnow()
        )
        await self._update_execution_result(result)
        return result

    async def _failed_result(self, context, start_time, e: Exception, llm=None) -> AgentExecutionResult:
        logger.error(f"[EXEC-LOGIC] Execution {context.execution_id} failed: {e}", exc_info=True)
        # What the run spent before it failed, e.g. when it ran out of budget.
        called_model = llm is not None and llm.used_tokens > 0
        message = str(e)
        if isinstance(e, TimeoutError) and not message:
            message = f"The model did not answer within {context.timeout_seconds} seconds"
        retry = None
        if self._checkpointer is not None and _worth_retrying(e):
            retry = dict(self._checkpointer.progress or {"mode": "start", "context": context.model_dump(mode="json")})
            if llm is not None:
                retry["spent"] = llm.spent()
        result = AgentExecutionResult(
            execution_id=context.execution_id,
            status=ExecutionStatus.FAILED,
            error_message=message,
            tokens_used=llm.used_tokens if called_model else None,
            cost=llm.used_cost if called_model else None,
            execution_time_ms=int((time.time() - start_time) * 1000),
            completed_at=datetime.utcnow()
        )
        await self._update_execution_result(result, retry=retry)
        return result

    # --- Tool approvals -------------------------------------------------------

    @staticmethod
    def _tool_run_context(context: AgentExecutionContext) -> Dict[str, Any]:
        """Who is calling a tool, for the tool audit record."""
        out: Dict[str, Any] = {"execution_id": context.execution_id}
        if context.session_id:
            out["session_id"] = context.session_id
        if context.chain_execution_id:
            out["chain_execution_id"] = context.chain_execution_id
        return out

    async def _tool_gate(self, context: AgentExecutionContext):
        from .tool_approval import ToolApprovalService, ToolGate

        decided = await ToolApprovalService(self.session).decided_for_run(context.execution_id)
        return ToolGate(self.session, decided)

    async def _pause_for_approval(self, context, start_time, request: ToolApprovalRequired,
                                  resume_state: Dict[str, Any]) -> AgentExecutionResult:
        """Record the call that needs approval and stop the run in AWAITING_APPROVAL."""
        from .tool_approval import ToolApprovalService, approval_summary

        self._stop_clock()
        await self._ensure_execution_row(context)
        approval = await ToolApprovalService(self.session).create_request(
            context, request, {**resume_state, "context": context.model_dump(mode="json")}
        )
        logger.info(
            f"[EXEC-LOGIC] Execution {context.execution_id} waits for approval {approval.id} "
            f"of tool {request.tool_name}"
        )
        result = AgentExecutionResult(
            execution_id=context.execution_id,
            status=ExecutionStatus.AWAITING_APPROVAL,
            output_data={"awaiting_approval": True, "approval": approval_summary(approval)},
            tokens_used=(resume_state.get("spent") or {}).get("tokens") or None,
            cost=(resume_state.get("spent") or {}).get("cost"),
            execution_time_ms=int((time.time() - start_time) * 1000),
        )
        await self._update_execution_result(result)
        return result

    async def _ensure_execution_row(self, context: AgentExecutionContext) -> None:
        """Inline runs (chains, MCP) have no agent_executions row until they pause."""
        if await self.get_by_id(context.execution_id):
            return
        self.session.add(AgentExecution(
            id=uuid.UUID(context.execution_id),
            agent_id=uuid.UUID(context.agent_id),
            session_id=context.session_id,
            input_data=context.input_data,
            status=ExecutionStatus.RUNNING.value,
            started_at=context.started_at,
            created_by=uuid.UUID(context.user_id) if context.user_id else None,
        ))
        await self.session.flush()

    async def resume_after_approval(self, resume_state: Dict[str, Any],
                                    workflow_spend: Optional[WorkflowSpend] = None) -> AgentExecutionResult:
        """Continue a run that paused for approval (the decision is already recorded)."""
        context = AgentExecutionContext(**resume_state["context"], workflow_spend=workflow_spend)
        self._checkpointer = run_recovery.AgentCheckpointer.for_run(context)
        if self._checkpointer is not None:
            await self._checkpointer.save(self.session, resume_state)
        return await self._carry_on(context, resume_state)

    async def resume_interrupted(self, state: Dict[str, Any],
                                 workflow_spend: Optional[WorkflowSpend] = None) -> AgentExecutionResult:
        """Continue a run from its last checkpoint after a restart, or start it again
        if it hadn't called a tool yet."""
        context = AgentExecutionContext(**state["context"], workflow_spend=workflow_spend)
        self._checkpointer = run_recovery.AgentCheckpointer.for_run(context)
        if self._checkpointer is not None:
            self._checkpointer.progress = state
        return await self._carry_on(context, state)

    async def retry_step(self, state: Dict[str, Any], lease: run_recovery.Lease,
                         workflow_spend: Optional[WorkflowSpend] = None) -> AgentExecutionResult:
        """Make the attempt at a failed workflow step that ``state`` describes.

        It carries on from the step's last checkpoint, like a run interrupted by a
        restart: tool calls that ended keep their results, and one that was cut off
        is not repeated. Tokens and cost of the earlier attempts still count.
        Raises RunLeaseLost if the workflow run has ended meanwhile.
        """
        context = AgentExecutionContext(**state["context"], workflow_spend=workflow_spend)
        self._checkpointer = run_recovery.AgentCheckpointer(
            lease, context.execution_id, context.chain_execution_id, context.chain_node_id, workflow_spend,
        )
        await self._checkpointer.save(self.session, state)
        return await self._carry_on(context, state)

    async def _carry_on(self, context: AgentExecutionContext, resume_state: Dict[str, Any]) -> AgentExecutionResult:
        self.lifecycle.active_executions[context.execution_id] = context
        await self._update_execution_status(context.execution_id, ExecutionStatus.RUNNING)
        if self.memory_service is None:
            self.memory_service = await self._create_memory_service(self.session)
        return await self._execute_agent_logic(context, resume_state=resume_state)

    async def _resume_native_traced(self, context: AgentExecutionContext,
                                    state: Dict[str, Any]) -> AgentExecutionResult:
        start_time = time.time()
        llm: Optional[RunModels] = None
        try:
            agent = await self._get_agent(context.agent_id)
            if not agent:
                raise AgentSetupError(f"Agent {context.agent_id} not found")
            trace.get_current_span().update_name(f"invoke_agent {agent.name}")
            guardrails = self._get_guardrails()
            policy = GuardrailPolicy.from_agent_config(agent.config, self._default_pii_mode())
            user_content = state.get("user_content", "")
            policy.user_prompt = user_content
            audit_ctx = self._guardrail_audit_context(context)
            agent_config, custom_creds, _ = await self._resolve_model(agent, context)
            llm = await self._run_models(agent, context, agent_config)
            # Calls made before the pause count towards the run's budgets and cost.
            earlier = (state.get("loop") or {}).get("usage") or {}  # runs paused by older versions
            llm.add_spent(state.get("spent") or {"tokens": earlier.get("total_tokens"), "cost": earlier.get("cost")})
            gate = await self._tool_gate(context)
            loop_result = await asyncio.wait_for(
                self._run_native_tool_loop(
                    None, agent.available_tools or [], agent_config, custom_creds,
                    context, guardrails, policy, audit_ctx, get_settings().agent_runtime,
                    gate=gate, resume=state["loop"], llm=llm, user_content=user_content,
                ),
                timeout=context.timeout_seconds,
            )
            if loop_result.paused:
                return await self._pause_for_approval(
                    context, start_time, loop_result.paused.request,
                    {**state, "loop": loop_result.paused.checkpoint, "spent": llm.spent()},
                )
            llm_response, repair_tokens = loop_result.response, 0
            if agent_config.output_schema:
                llm_response, repair_tokens = await self._ensure_structured_output(
                    llm_response,
                    [{"role": "system", "content": agent.system_prompt or "You are a helpful assistant."},
                     {"role": "user", "content": user_content}],
                    agent_config, custom_creds, context, llm=llm,
                )
            return await self._finish_run(
                context, start_time, guardrails, policy, audit_ctx, user_content,
                llm_response, loop_result.usage, repair_tokens,
                loop_result.tool_executions, output_schema=agent_config.output_schema, llm=llm,
            )
        except run_recovery.RunLeaseLost:
            raise  # not our run any more: leave its status alone
        except GuardrailBlocked as e:
            return await self._blocked_result(context, start_time, e, llm=llm)
        except Exception as e:
            return await self._failed_result(context, start_time, e, llm=llm)
        finally:
            self._cleanup_execution(context.execution_id)

    # --- Native tool calling ------------------------------------------------

    async def _run_native_tool_loop(self, messages, available_tools, agent_config, credentials,
                                    context, guardrails, policy, audit_ctx, runtime_settings,
                                    gate=None, resume=None, llm=None, user_content=""):
        """Model call with the provider's own tool calling (see agent_runtime.py).

        Raises ValueError, which fails the run, if the model can't take tools:
        answering without them would silently drop part of the agent.
        """
        from .tool_executor import ToolExecutorService

        tool_service = ToolExecutorService(
            self.session, tool_gate=gate,
            run_context=self._tool_run_context(context),
        )
        tools_info = await tool_service.get_tools_info(available_tools)
        tools, name_map = build_tool_definitions(tools_info)
        if not tools:
            logger.warning(f"[EXEC-LOGIC] None of the agent's tools were found: {available_tools}")

        llm_messages = [LLMMessage(role=m["role"], content=m["content"]) for m in (messages or [])]
        tool_user_id = context.user_id or context.agent_id

        async def call_model(msgs, tool_defs, tool_choice):
            try:
                return await (llm or self.llm_service).generate(
                    msgs, agent_config, tools=tool_defs, tool_choice=tool_choice, credentials=credentials
                )
            except LLMToolsNotSupportedError as e:
                provider = getattr(agent_config.llm_provider, "value", agent_config.llm_provider)
                model = f"{provider}/{agent_config.model}"
                if llm is not None and llm.fallback:
                    model = llm.fallback["to"]
                raise AgentSetupError(_tools_unsupported_message(model, e.message)) from e

        async def run_tool(name, arguments):
            return await tool_service.execute_tool_by_name(name, arguments, tool_user_id, agent_id=context.agent_id)

        async def screen_result(text, call):
            # Context guardrail: tool results are untrusted data.
            kept = await self._screen_context(guardrails, policy, [text], f"tool_result:{call.name}", audit_ctx)
            return kept[0] if kept else None

        save = None
        if self._checkpointer is not None:
            async def save(loop):
                await self._checkpointer.save(self.session, {
                    "mode": "native", "loop": loop, "user_content": user_content,
                    "spent": llm.spent() if llm is not None else None,
                    "context": context.model_dump(mode="json"),
                })

        runtime = AgentRuntime(
            max_steps=runtime_settings.max_steps, max_tool_calls=runtime_settings.max_tool_calls
        )
        return await runtime.run_tool_loop(
            llm_messages, tools, call_model, run_tool, screen_result, name_map, resume=resume, save=save
        )

    # --- Guardrail helpers -------------------------------------------------

    def _get_guardrails(self) -> GuardrailPipeline:
        """Return the guardrail pipeline. Raises if guardrails are misconfigured (fail closed)."""
        if self._guardrails is None:
            self._guardrails = build_guardrail_pipeline(audit_sink=self._audit_guardrail_decision)
        return self._guardrails

    @staticmethod
    def _default_pii_mode() -> str:
        from ..config.settings import get_settings
        return get_settings().guardrails.pii_mode

    @staticmethod
    def _extract_user_input(input_data: Any):
        """Return (user_message, chat_history) from the run's input."""
        chat_history: List[Dict[str, Any]] = []
        if isinstance(input_data, dict):
            if "message" in input_data:
                user_content = str(input_data["message"])
            elif "input" in input_data:
                user_content = str(input_data["input"])
            else:
                user_content = str(input_data)
            history = input_data.get("chat_history")
            if isinstance(history, list):
                chat_history = [
                    {"role": h["role"], "content": str(h["content"])}
                    for h in history
                    if isinstance(h, dict) and "role" in h and "content" in h
                ]
        else:
            user_content = str(input_data)
        return user_content, chat_history

    async def _screen_chat_history(self, guardrails: GuardrailPipeline, policy: GuardrailPolicy,
                                   chat_history: List[Dict[str, Any]], audit_ctx: Dict[str, Any]):
        """Client-supplied history is input too: check it once, block if unsafe, redact PII per message."""
        if not chat_history:
            return chat_history
        joined = "\n".join(f"{h['role']}: {h['content']}" for h in chat_history)
        decision = await guardrails.enforce(joined, GuardrailStage.INPUT, policy, "chat_history", audit_ctx)
        if decision.action == GuardrailAction.REDACT:
            chat_history = [{**h, "content": redact_pii(h["content"])[0]} for h in chat_history]
        return chat_history

    async def _screen_context(self, guardrails: GuardrailPipeline, policy: GuardrailPolicy,
                              items: List[str], label: str, audit_ctx: Dict[str, Any]) -> List[str]:
        """Screen untrusted context items. Unsafe items are dropped; a failed check blocks the run."""
        kept: List[str] = []
        for i, item in enumerate(items):
            decision = await guardrails.check(item, GuardrailStage.CONTEXT, policy, f"{label}[{i}]", audit_ctx)
            if decision.failed_closed:
                raise GuardrailBlocked(decision)
            if decision.blocked:
                logger.warning(f"[GUARDRAILS] Dropped {label}[{i}]: {decision.summary()}")
                continue
            kept.append(decision.text)
        return kept

    @staticmethod
    def _guardrail_audit_context(context: AgentExecutionContext) -> Dict[str, Any]:
        """Which run a guardrail decision belongs to, for its audit record."""
        return {
            "execution_id": context.execution_id,
            "agent_id": context.agent_id,
            "user_id": context.user_id,
            "session_id": context.session_id,
            "chain_execution_id": context.chain_execution_id,
            "chain_node_id": context.chain_node_id,
        }

    async def _audit_guardrail_decision(self, decision: GuardrailDecision, ctx: Dict[str, Any]) -> None:
        """Record every guardrail decision in the audit trail (committed with the execution result)."""
        from ..models.audit import AuditLog, AuditEventType, AuditOutcome, AuditSeverity

        user_uuid = None
        if ctx.get("user_id"):
            try:
                user_uuid = uuid.UUID(str(ctx["user_id"]))
            except ValueError:
                user_uuid = None
        triggered = decision.action != GuardrailAction.ALLOW
        if decision.blocked:
            severity = AuditSeverity.HIGH
        elif triggered:
            severity = AuditSeverity.MEDIUM
        else:
            severity = AuditSeverity.LOW
        details = decision.to_dict()
        # An agent node's run id is not stored on the workflow run, so its decisions name the workflow run.
        for key in ("chain_execution_id", "chain_node_id"):
            if ctx.get(key):
                details[key] = str(ctx[key])
        self.session.add(AuditLog(
            # The database default is the transaction's start, the same for every check in it.
            timestamp=datetime.now(timezone.utc),
            event_type=(AuditEventType.GUARDRAIL_TRIGGERED if triggered else AuditEventType.GUARDRAIL_CHECKED).value,
            event_id=str(uuid.uuid4()),
            correlation_id=str(ctx.get("execution_id") or uuid.uuid4()),
            user_id=user_uuid,
            session_id=ctx.get("session_id"),
            source_service="agent_executor",
            resource_type="agent",
            resource_id=str(ctx.get("agent_id")) if ctx.get("agent_id") else None,
            action=f"guardrail_{decision.stage.value}",
            outcome=(AuditOutcome.FAILURE if decision.blocked else AuditOutcome.SUCCESS).value,
            severity=severity.value,
            message=f"{decision.stage.value}/{decision.label}: {decision.action.value}",
            details=details,
        ))

    def _cleanup_execution(self, execution_id: str):
        if execution_id in self.lifecycle.active_executions:
            del self.lifecycle.active_executions[execution_id]
        if execution_id in self.lifecycle.execution_tasks:
            # Task is running this cleanup, don't cancel self
            del self.lifecycle.execution_tasks[execution_id]

    async def _get_agent(self, agent_id: str) -> Optional[Agent]:
        """Also finds a deleted agent, so that a run in progress can finish."""
        stmt = select(Agent).where(Agent.id == agent_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def _update_execution_status(self, execution_id: str, status: ExecutionStatus):
        stmt = update(AgentExecution).where(AgentExecution.id == execution_id).values(status=status.value)
        await self.session.execute(stmt)
        await self.session.commit()

    async def _update_execution_result(self, result: AgentExecutionResult, retry: Optional[Dict[str, Any]] = None):
        self._stop_clock()
        if self._checkpointer is not None:
            await self._checkpointer.finish(self.session, result, retry)
        stmt = update(AgentExecution).where(AgentExecution.id == result.execution_id).values(
            status=result.status.value,
            output_data=result.output_data,
            error_message=result.error_message,
            tokens_used=result.tokens_used,
            execution_time_ms=result.execution_time_ms,
            cost=result.cost,
            completed_at=result.completed_at
        )
        await self.session.execute(stmt)
        await self.session.commit()
    
    def _prepare_llm_request(self, agent: Agent, context: AgentExecutionContext, memory_context: List):
        system_prompt = agent.system_prompt or "You are a helpful assistant."
        if memory_context:
            system_prompt += f"\nContext: {memory_context}"
        return {
            "provider": agent.config.get("llm_provider", "ollama"),
            "model": agent.config.get("model_name", "llama3.2:latest"),
            "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": str(context.input_data)}],
            "stream": False
        }
    
    def _get_execution_progress(self, context) -> Dict:
        return {"runtime": (datetime.utcnow() - context.started_at).total_seconds()}