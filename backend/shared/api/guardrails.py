# Guardrails API
"""Endpoints to try content against the guardrails and read violation stats.

Guardrails are enforced inside every agent run (see services/agent_executor.py);
these endpoints run the same pipeline on demand, for testing policies and for
dashboards. All endpoints require a signed-in user.
"""
from datetime import datetime
from typing import Any, Dict, Optional
import logging

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ..api.auth import get_current_user
from ..config.settings import get_settings
from ..database.connection import get_async_db
from ..services.guardrails import GuardrailsService, ValidationResult

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/guardrails", tags=["guardrails"])


class ValidateContentRequest(BaseModel):
    content: str = Field(..., description="Content to validate")
    agent_id: Optional[str] = Field(None, description="Agent ID if applicable")
    session_id: Optional[str] = Field(None, description="Session ID if applicable")


class ValidationResultResponse(BaseModel):
    is_valid: bool
    violations: list[str]
    violation_types: list[str]
    risk_score: float
    risk_level: str
    sanitized_content: Optional[str]
    confidence: float
    processing_time_ms: float
    metadata: Dict[str, Any]


class ViolationStatsResponse(BaseModel):
    period: Dict[str, str]
    total_violations: int
    critical_violations: int
    high_violations: int
    medium_violations: int


class GuardrailsStatusResponse(BaseModel):
    classifier: str
    injection_classifier: str
    policy_version: str
    pii_mode: str


def _to_response(result: ValidationResult) -> ValidationResultResponse:
    return ValidationResultResponse(
        is_valid=result.is_valid,
        violations=result.violations,
        violation_types=[vt.value for vt in result.violation_types],
        risk_score=result.risk_score,
        risk_level=result.risk_level.value,
        sanitized_content=result.sanitized_content,
        confidence=result.confidence,
        processing_time_ms=result.processing_time_ms,
        metadata=result.metadata,
    )


@router.post("/validate/input", response_model=ValidationResultResponse)
async def validate_input(
    request: ValidateContentRequest,
    session: AsyncSession = Depends(get_async_db),
    current_user=Depends(get_current_user),
):
    """Run the input guardrails (rule pre-filter + classifier) on a piece of text."""
    service = GuardrailsService(session)
    result = await service.validate_agent_input(
        agent_id=request.agent_id,
        user_id=str(current_user.id),
        content=request.content,
        session_id=request.session_id,
    )
    return _to_response(result)


@router.post("/validate/output", response_model=ValidationResultResponse)
async def validate_output(
    request: ValidateContentRequest,
    session: AsyncSession = Depends(get_async_db),
    current_user=Depends(get_current_user),
):
    """Run the output guardrails on a piece of text."""
    service = GuardrailsService(session)
    result = await service.validate_agent_output(
        agent_id=request.agent_id,
        user_id=str(current_user.id),
        content=request.content,
        session_id=request.session_id,
    )
    return _to_response(result)


@router.get("/violations/stats", response_model=ViolationStatsResponse)
async def get_violation_stats(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    session: AsyncSession = Depends(get_async_db),
    current_user=Depends(get_current_user),
):
    """Counts of guardrail decisions that blocked or redacted content."""
    try:
        start_dt = datetime.fromisoformat(start_date) if start_date else None
        end_dt = datetime.fromisoformat(end_date) if end_date else None
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid date format: {e}")
    service = GuardrailsService(session)
    stats = await service.get_violation_stats(start_date=start_dt, end_date=end_dt)
    return ViolationStatsResponse(**stats)


@router.get("/status", response_model=GuardrailsStatusResponse)
async def guardrails_status(current_user=Depends(get_current_user)):
    """Which classifiers and policy version agent runs are checked against."""
    cfg = get_settings().guardrails
    return GuardrailsStatusResponse(
        classifier=cfg.classifier,
        injection_classifier=cfg.injection_classifier,
        policy_version=cfg.policy_version,
        pii_mode=cfg.pii_mode,
    )
