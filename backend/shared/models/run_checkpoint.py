"""Progress of runs in flight, so an interrupted run can carry on.

A row exists only while an agent or workflow run is in progress; it is deleted
when the run ends or pauses for approval. See shared/services/run_recovery.py.
"""

import uuid
from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import DateTime, Index, Integer, String, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from shared.database.connection import Base


class RunCheckpoint(Base):
    __tablename__ = "run_checkpoints"

    # agent_executions.id or chain_executions.id. For an agent node of a
    # workflow, the agent run's id (it may have no agent_executions row).
    run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)

    # Set for agent nodes only. They hold no lease of their own: the
    # workflow run's lease covers them.
    chain_execution_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
    chain_node_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Where to carry on. Holds the conversation; never returned by the API.
    state: Mapped[Dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))

    # The lease: who runs it, and when they last said so. No token: released.
    lease_token: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    heartbeat_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    # How often the run was picked up after an interruption.
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    __table_args__ = (
        Index("idx_run_checkpoints_chain_node", "chain_execution_id", "chain_node_id"),
        Index("idx_run_checkpoints_heartbeat", "heartbeat_at"),
    )
