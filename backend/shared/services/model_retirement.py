"""Which configured models, agents and workflow steps use a model OpenAI is shutting down.

The dates are in llm_providers/retirements.py. Models served from another base
URL (LM Studio, vLLM, a gateway) are left out: OpenAI's dates don't apply there.
"""

import logging
import os
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.agent import Agent
from ..models.chain import Chain, ChainNode
from ..models.llm_model import LLMModel
from ..schemas.llm_model import ModelRetirementResponse, ModelUsage
from .agent_runtime import provider_key
from .llm_providers.retirements import find_retirement

logger = logging.getLogger(__name__)

_MODEL_KEYS = ("llm_provider", "model_name", "fallback_model")


def _is_openai_host(url: Optional[str]) -> bool:
    if not url or not url.strip():
        return True
    host = urlparse(url.strip()).hostname or ""
    return host == "api.openai.com" or host.endswith(".api.openai.com")


def _models_of(config: Dict[str, Any]) -> List[Tuple[str, str, str]]:
    """(role, provider id, model) for the models a run with this config calls."""
    found = [("model", config.get("llm_provider"), config.get("model_name"))]
    fallback = config.get("fallback_model")
    if isinstance(fallback, dict):
        found.append(("fallback", fallback.get("llm_provider"), fallback.get("model_name") or fallback.get("model")))
    return [(role, provider_key(str(p)), str(m).strip()) for role, p, m in found if p and m]


class ModelRetirementService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def list_retirements(self, include_workflows: bool = True,
                               day: Optional[date] = None) -> List[ModelRetirementResponse]:
        """Retiring models in use, the first to shut down first."""
        day = day or datetime.now(timezone.utc).date()
        configured = [
            (provider_key(provider), name.strip().lower(), api_base)
            for provider, name, api_base in await self.session.execute(
                select(LLMModel.provider, LLMModel.name, LLMModel.api_base).where(LLMModel.is_deleted.is_(False))
            )
        ]
        found: Dict[str, ModelRetirementResponse] = {}

        def entry(provider: str, model: str, api_base: Optional[str]) -> Optional[ModelRetirementResponse]:
            retirement = find_retirement(provider, model)
            if retirement is None or not _is_openai_host(api_base or os.environ.get("OPENAI_BASE_URL")):
                return None
            return found.setdefault(model.lower(), ModelRetirementResponse(
                provider=provider,
                model=model.lower(),
                shutdown_date=retirement.shutdown_date,
                is_shut_down=retirement.is_shut_down(day),
                replacement=retirement.replacement,
                replacement_configured=any(
                    p == provider and name == retirement.replacement for p, name, _ in configured
                ),
            ))

        def api_base_for(provider: str, model: str) -> Optional[str]:
            """The API Base a run uses: AgentExecutorService._model_credentials matches the same way."""
            same_provider = [(name, base) for p, name, base in configured if p == provider]
            exact = [base for name, base in same_provider if name == model.lower()]
            partial = [base for name, base in same_provider if model.lower() in name]
            return next(iter(exact or partial), None)

        def add_usages(config: Dict[str, Any], **usage: Any) -> None:
            for role, provider, model in _models_of(config):
                retiring = entry(provider, model, api_base_for(provider, model))
                if retiring is not None:
                    retiring.used_by.append(ModelUsage(role=role, **usage))

        for provider, name, api_base in configured:
            retiring = entry(provider, name, api_base)
            if retiring is not None:
                retiring.configured = True

        agents = await self.session.execute(
            select(Agent.id, Agent.name, Agent.config).where(Agent.is_deleted.is_(False)).order_by(Agent.name)
        )
        for agent_id, name, config in agents:
            add_usages(config or {}, type="agent", id=agent_id, name=name)

        if include_workflows:
            steps = await self.session.execute(
                select(Chain.id, Chain.name, ChainNode.label, ChainNode.config, Agent.config)
                .join(ChainNode, ChainNode.chain_id == Chain.id)
                .join(Agent, Agent.id == ChainNode.agent_id)
                .where(Chain.is_deleted.is_(False), ChainNode.is_deleted.is_(False))
                .order_by(Chain.name, ChainNode.order_index)
            )
            for chain_id, name, label, node_config, agent_config in steps:
                own = {key: value for key, value in (node_config or {}).items() if key in _MODEL_KEYS}
                # A step that only sets one of the two models is listed for that one;
                # the other is the agent's and is listed there.
                merged = {**(agent_config or {}), **own}
                if "fallback_model" not in own:
                    merged.pop("fallback_model", None)
                if not {"llm_provider", "model_name"} & own.keys():
                    merged.pop("model_name", None)
                add_usages(merged, type="workflow", id=chain_id, name=name, step=label)

        return sorted(found.values(), key=lambda r: (r.shutdown_date, r.model))


async def log_model_retirements(session: AsyncSession) -> None:
    """Log a warning per retiring model at startup, for installs that are only used through the API."""
    for item in await ModelRetirementService(session).list_retirements():
        agents = len({u.id for u in item.used_by if u.type == "agent"})
        workflows = len({u.id for u in item.used_by if u.type == "workflow"})
        logger.warning(
            f"OpenAI {'shut down' if item.is_shut_down else 'shuts down'} {item.model} on {item.shutdown_date}; "
            f"{agents} agent(s) and {workflows} workflow(s) are set to use it. Recommended instead: {item.replacement}"
        )
