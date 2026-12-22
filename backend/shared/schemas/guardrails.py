"""Guardrail decisions of a run, as the API returns them."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class GuardrailProviderVerdict(BaseModel):
    """One provider's verdict. Its reason can quote the checked text, so it stays in the audit log."""
    provider: str = Field(..., description="Provider, e.g. rules or llama_guard")
    action: str = Field(..., description="allow, redact or block")
    error: bool = Field(False, description="The provider failed, so it blocked")


class GuardrailDecisionResponse(BaseModel):
    """One guardrail check of a run."""
    checked_at: datetime
    stage: str = Field(..., description="input, context or output")
    label: str = Field("", description="What was checked, e.g. user_message or tool_result:search[0]")
    action: str = Field(..., description="allow, redact or block. A blocked context item is dropped and the run goes on, "
                                         "unless failed_closed is true")
    categories: List[str] = Field(default_factory=list)
    failed_closed: bool = Field(False, description="The check itself failed, which stops the run")
    duration_ms: Optional[float] = None
    policy_version: Optional[str] = None
    providers: List[GuardrailProviderVerdict] = Field(default_factory=list)
    node_id: Optional[str] = Field(None, description="Workflow step, for workflow runs")


class RunGuardrailsResponse(BaseModel):
    """The guardrail checks of one run, in the order they ran."""
    decisions: List[GuardrailDecisionResponse]
