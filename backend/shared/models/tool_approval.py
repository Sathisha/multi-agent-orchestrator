"""Human approval for side-effecting tool calls and workflow approval steps.

A tool marked ``requires_approval`` (see Tool.requires_approval) does not run
when an agent calls it. The run pauses in the ``awaiting_approval`` state and
a ToolApproval row records the call. A user holding ``tool.approve`` approves
or rejects it (shared/api/tool_approvals.py) and the run continues from where
it stopped (shared/services/tool_approval.py).

An approval step (a chain node of type ``approval``) uses the same table with
``kind = workflow_step``: tool_name holds the step's label, arguments the data
the reviewer sees, and there is no agent run.

An input step (type ``input``) is the same with ``kind = workflow_input``: the
fields to fill in are in ``resume_state``, and approving it stores the answers
in ``result``.
"""

import hashlib
import json
import uuid
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import DateTime, ForeignKey, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from shared.models.base import BaseEntity
from shared.schemas.step_input import StepInputField


class ToolApprovalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    CANCELLED = "cancelled"  # the run ended before anyone decided


class ApprovalKind(str, Enum):
    TOOL_CALL = "tool_call"
    WORKFLOW_STEP = "workflow_step"
    WORKFLOW_INPUT = "workflow_input"


# Status shared by agent and chain executions while a call waits for a person.
AWAITING_APPROVAL = "awaiting_approval"


def arguments_hash(arguments: Optional[Dict[str, Any]]) -> str:
    """Stable hash of a call's arguments, to match a decision to a call."""
    canonical = json.dumps(arguments or {}, sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class ToolApproval(BaseEntity):
    __tablename__ = "tool_approvals"

    status: Mapped[str] = mapped_column(String(20), nullable=False, default=ToolApprovalStatus.PENDING.value, index=True)

    kind: Mapped[str] = mapped_column(
        String(20), nullable=False, default=ApprovalKind.TOOL_CALL.value, server_default=ApprovalKind.TOOL_CALL.value
    )
    # What the reviewer is asked to check (workflow steps only).
    instructions: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    tool_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tools.id", ondelete="SET NULL"), nullable=True, index=True
    )
    tool_name: Mapped[str] = mapped_column(String(255), nullable=False)
    arguments: Mapped[Dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    arguments_hash: Mapped[str] = mapped_column(String(64), nullable=False)

    # The paused run. agent_execution_id is the id of the agent run (an
    # agent_executions row); for an agent node of a chain the chain run and
    # node are recorded too, so the chain continues after the decision.
    # A workflow step has no agent run, so agent_execution_id is empty.
    agent_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True, index=True)
    agent_execution_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    chain_execution_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True, index=True)
    chain_node_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    requested_by: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True, index=True)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    decided_by: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Set when the run has been picked up again after the decision.
    resumed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    # Set when the approved call ran; its result is kept so a replayed run
    # gets the same answer instead of running the tool twice.
    # For an input step, result holds the person's answers.
    executed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    result: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSONB, nullable=True)

    # Where the run stopped (transcript, pending calls, the screened user
    # message). Internal; never returned by the API, except the fields of an input step.
    resume_state: Mapped[Dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))

    @property
    def is_workflow_step(self) -> bool:
        """An approval or input step of a workflow, not an agent's tool call."""
        return self.kind != ApprovalKind.TOOL_CALL.value

    @property
    def input_fields(self) -> Optional[List[StepInputField]]:
        """What an input step asks for; None for anything else."""
        if self.kind != ApprovalKind.WORKFLOW_INPUT.value:
            return None
        return [StepInputField.model_validate(f) for f in (self.resume_state or {}).get("fields", [])]

    @property
    def input_values(self) -> Optional[Dict[str, Any]]:
        """The answers given to an input step."""
        return self.result if self.kind == ApprovalKind.WORKFLOW_INPUT.value else None


class ToolApprovalDecision(BaseModel):
    """Body of approve and reject."""

    reason: Optional[str] = Field(default=None, max_length=2000)
    values: Optional[Dict[str, Any]] = Field(
        default=None, description="Answers to an input step, by field name. Only used when approving one",
    )


class ToolApprovalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: ToolApprovalStatus
    kind: ApprovalKind = ApprovalKind.TOOL_CALL
    instructions: Optional[str] = Field(None, description="What to check (workflow steps only)")
    tool_id: Optional[uuid.UUID] = None
    tool_name: str = Field(..., description="The tool, or the step's label for a workflow step")
    arguments: Dict[str, Any] = Field({}, description="The call's arguments, or the data a workflow step shows the reviewer")
    agent_id: Optional[uuid.UUID] = None
    agent_name: Optional[str] = None
    agent_execution_id: Optional[str] = None
    chain_execution_id: Optional[uuid.UUID] = None
    chain_name: Optional[str] = None
    chain_node_id: Optional[str] = None
    requested_by: Optional[uuid.UUID] = None
    requested_by_email: Optional[str] = None
    created_at: datetime
    expires_at: Optional[datetime] = None
    decided_by: Optional[uuid.UUID] = None
    decided_by_email: Optional[str] = None
    decided_at: Optional[datetime] = None
    decision_reason: Optional[str] = None
    resumed_at: Optional[datetime] = None
    executed_at: Optional[datetime] = None
    input_fields: Optional[List[StepInputField]] = Field(None, description="What an input step asks for")
    input_values: Optional[Dict[str, Any]] = Field(None, description="The answers given to an input step")


class ToolApprovalListResponse(BaseModel):
    items: list[ToolApprovalResponse]
    total: int
