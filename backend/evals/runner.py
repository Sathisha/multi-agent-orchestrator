"""Runs evaluation sets through the agent executor against one model."""

import os
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from shared.models.agent import Agent, LLMProvider
from shared.services.agent_executor import AgentExecutorService, ExecutionStatus
from shared.services.agent_templates import AgentTemplateService

from .checks import problems
from .dataset import EvalCase, EvalSet


def parse_model(value: str) -> Tuple[str, str]:
    """"provider/model" as (provider, model). The model name may contain slashes."""
    provider, _, model = value.strip().partition("/")
    known = [p.value for p in LLMProvider]
    if provider not in known or not model:
        raise ValueError(f"{value!r} is not provider/model with a provider of {', '.join(known)}")
    return provider, model


def template_agent(template_id: str, provider: str, model: str) -> Agent:
    """An agent with the template's prompt and settings, on the given model."""
    template = AgentTemplateService.get_template(template_id)
    if template is None:
        raise ValueError(f"Unknown template {template_id!r}")
    config = template.default_config.model_dump(mode="json", exclude_none=True)
    config.update(llm_provider=provider, model=model, model_name=model)
    return Agent(
        id=uuid.uuid4(),
        name=template.name,
        type=template.agent_type,
        config=config,
        system_prompt=template.default_config.system_prompt,
        # As in the app: creating an agent from a template attaches no tools.
        available_tools=[],
    )


class EvalExecutor(AgentExecutorService):
    """The real executor, guardrails included, without a database.

    Only persistence is replaced. Provider keys come from the environment.
    """

    def __init__(self, agent: Agent):
        super().__init__(session=None)
        self._agent = agent
        # Never score another provider's answer as this model's.
        self.llm_service._fallback_enabled = False

    async def _get_agent(self, agent_id):
        return self._agent

    @staticmethod
    async def _create_memory_service(session):
        return None

    async def _model_credentials(self, raw_provider, model_name) -> Optional[Dict[str, Any]]:
        if raw_provider == LLMProvider.OPENAI.value and os.environ.get("OPENAI_BASE_URL"):
            return {
                "api_key": os.environ.get("OPENAI_API_KEY") or "not-needed",
                "base_url": os.environ["OPENAI_BASE_URL"],
            }
        return None  # the provider's own environment variables

    async def _update_execution_result(self, result, retry=None):
        pass

    async def _audit_guardrail_decision(self, decision, ctx):
        pass


@dataclass
class CaseResult:
    template: str
    case: str
    answer: str = ""
    problems: List[str] = field(default_factory=list)
    error: Optional[str] = None  # the run did not complete, so there is no answer to judge
    tokens: int = 0
    cost: Optional[float] = None
    time_ms: int = 0

    @property
    def passed(self) -> bool:
        return self.error is None and not self.problems


async def run_case(executor: EvalExecutor, template_id: str, case: EvalCase) -> CaseResult:
    run = await executor.execute_agent(
        agent_id=str(executor._agent.id),
        input_data={
            "message": case.message,
            "chat_history": [turn.model_dump() for turn in case.chat_history],
        },
        config={"memory_enabled": False},
    )
    result = CaseResult(
        template_id, case.id, tokens=run.tokens_used or 0, cost=run.cost, time_ms=run.execution_time_ms or 0
    )
    if run.status != ExecutionStatus.COMPLETED:
        result.error = f"{run.status.value}: {run.error_message}"
        return result
    result.answer = (run.output_data or {}).get("content") or ""
    result.problems = problems(result.answer, case.checks)
    return result


async def run_set(
    eval_set: EvalSet, provider: str, model: str, repeat: int = 1, on_result=None
) -> List[CaseResult]:
    """Runs every case ``repeat`` times; one result per run."""
    executor = EvalExecutor(template_agent(eval_set.template, provider, model))
    results = []
    for case in eval_set.cases:
        for _ in range(repeat):
            result = await run_case(executor, eval_set.template, case)
            results.append(result)
            if on_result:
                on_result(result)
    return results
