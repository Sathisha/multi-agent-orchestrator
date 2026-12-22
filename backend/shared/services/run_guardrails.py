"""Reads the guardrail decisions of one agent or workflow run from the audit log.

The audit log has a row for every check, written by
``AgentExecutorService._audit_guardrail_decision``. Traces don't: they are
opt-in, sampled and leave the backend.
"""

from datetime import timedelta
from typing import List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.audit import AuditEventType, AuditLog
from ..models.chain import ChainExecution
from ..schemas.guardrails import GuardrailDecisionResponse, GuardrailProviderVerdict

_EVENT_TYPES = (AuditEventType.GUARDRAIL_CHECKED.value, AuditEventType.GUARDRAIL_TRIGGERED.value)

# Checks of one transaction have the same timestamp in rows written before it was set explicitly.
_STAGE_ORDER = {"input": 0, "context": 1, "output": 2}

# Allowance for the database's clock differing from the backend's.
_CLOCK_MARGIN = timedelta(minutes=5)


async def agent_run_decisions(session: AsyncSession, execution_id: str) -> List[GuardrailDecisionResponse]:
    """Decisions of an agent run."""
    return await _decisions(session, AuditLog.correlation_id == str(execution_id))


async def chain_run_decisions(session: AsyncSession, execution: ChainExecution) -> List[GuardrailDecisionResponse]:
    """Decisions of every agent step of a workflow run."""
    # The id inside details has no index; the run's time span, which has one, keeps the search small.
    filters = [
        AuditLog.timestamp >= execution.created_at - _CLOCK_MARGIN,
        AuditLog.details["chain_execution_id"].astext == str(execution.id),
    ]
    if execution.completed_at is not None:
        filters.append(AuditLog.timestamp <= execution.completed_at + _CLOCK_MARGIN)
    return await _decisions(session, *filters)


async def _decisions(session: AsyncSession, *filters) -> List[GuardrailDecisionResponse]:
    rows = (await session.execute(
        select(AuditLog.timestamp, AuditLog.details)
        .where(AuditLog.event_type.in_(_EVENT_TYPES), *filters)
        .order_by(AuditLog.timestamp)
    )).all()
    decisions = [_to_response(timestamp, details or {}) for timestamp, details in rows]
    return sorted(decisions, key=lambda d: (d.checked_at, _STAGE_ORDER.get(d.stage, 1)))


def _to_response(timestamp, details) -> GuardrailDecisionResponse:
    return GuardrailDecisionResponse(
        checked_at=timestamp,
        stage=details.get("stage", ""),
        label=details.get("label") or "",
        action=details.get("action", ""),
        categories=details.get("categories") or [],
        failed_closed=bool(details.get("failed_closed")),
        duration_ms=details.get("duration_ms"),
        policy_version=details.get("policy_version"),
        providers=[
            GuardrailProviderVerdict(
                provider=v.get("provider", ""), action=v.get("action", ""), error=bool(v.get("error"))
            )
            for v in details.get("verdicts") or []
        ],
        node_id=details.get("chain_node_id"),
    )
