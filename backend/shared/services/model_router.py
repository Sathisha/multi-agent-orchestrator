"""Per-run model routing: an agent's fallback model and its token and cost budgets.

Agent config (and a workflow node's config, which overrides it):

    "fallback_model": {"llm_provider": "anthropic", "model_name": "claude-sonnet-5-5"}
    "max_total_tokens": 20000
    "max_cost_usd": 0.50

``RunModels`` wraps the LLM service for one run. Every model call of the run
goes through it (tool selection, the native tool loop and the answer), so:

* when the agent's model fails with a provider error (unreachable, rate
  limited, refused credentials, server error) or gives no answer (it declined,
  or used up max_tokens on reasoning), the call is retried once on the fallback model, and the rest of the run stays on the fallback;
* tokens are counted across all calls, and a call that would start after the
  budget is used up raises ``TokenBudgetExceeded``, so the run fails instead
  of spending more;
* cost is summed the same way, and a call that would start after
  ``max_cost_usd`` is used up raises ``CostBudgetExceeded``. A cost budget only
  works if every call reports a cost, so a model without a known price
  (llm_providers/pricing.py) raises ``CostUnknown`` before it is called.

Requests the model rejected as invalid (``LLMValidationError``, including
"this model can't take tools") are not retried on the fallback: they are the
caller's to handle.
"""

import logging
import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from .agent_runtime import provider_key
from .llm_providers.base import LLMError, LLMResponse, LLMValidationError, raise_if_no_answer
from .llm_providers.pricing import has_known_cost

logger = logging.getLogger(__name__)

MAX_TOTAL_TOKENS_LIMIT = 10_000_000
MAX_COST_USD_LIMIT = 10_000


def format_usd(amount: float) -> str:
    """Dollars, with enough digits to tell small amounts apart ("$0.50", "$0.0012")."""
    whole, _, decimals = f"{amount:.6f}".partition(".")
    return f"${whole}.{decimals.rstrip('0').ljust(2, '0')}"


class RunBudgetError(Exception):
    """A budget stops the run: no further model call may start."""


class TokenBudgetExceeded(RunBudgetError):
    """The run used its token budget (``max_total_tokens``)."""

    def __init__(self, used: int, budget: int):
        self.used = used
        self.budget = budget
        super().__init__(f"Token budget exceeded: the run used {used} of its {budget} tokens")


class CostBudgetExceeded(RunBudgetError):
    """The run used its cost budget (``max_cost_usd``)."""

    def __init__(self, used: float, budget: float):
        self.used = used
        self.budget = budget
        super().__init__(f"Cost budget exceeded: the run used {format_usd(used)} of its {format_usd(budget)}")


class CostUnknown(RunBudgetError):
    """The run has a cost budget, but what it spends can't be worked out."""


class ModelRoutingConfigError(ValueError):
    """``fallback_model``, ``max_total_tokens`` or ``max_cost_usd`` is not usable."""


@dataclass
class FallbackModel:
    llm_provider: str
    model_name: str

    @property
    def label(self) -> str:
        return f"{self.llm_provider}/{self.model_name}"


def parse_fallback_model(value: Any) -> Optional[FallbackModel]:
    if value in (None, "", {}):
        return None
    if not isinstance(value, dict):
        raise ModelRoutingConfigError('fallback_model must be an object with "llm_provider" and "model_name"')
    provider = str(value.get("llm_provider") or "").strip()
    model = str(value.get("model_name") or value.get("model") or "").strip()
    if not provider or not model:
        raise ModelRoutingConfigError('fallback_model needs both "llm_provider" and "model_name"')
    return FallbackModel(llm_provider=provider, model_name=model)


def parse_token_budget(value: Any) -> Optional[int]:
    if value in (None, "", 0):
        return None
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    if isinstance(value, bool) or not isinstance(value, int):
        raise ModelRoutingConfigError("max_total_tokens must be a whole number")
    if value < 1 or value > MAX_TOTAL_TOKENS_LIMIT:
        raise ModelRoutingConfigError(f"max_total_tokens must be between 1 and {MAX_TOTAL_TOKENS_LIMIT}")
    return value


def parse_cost_budget(value: Any) -> Optional[float]:
    if value in (None, "") or (value == 0 and not isinstance(value, bool)):
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ModelRoutingConfigError("max_cost_usd must be an amount in US dollars")
    try:
        amount = float(value)
    except (ValueError, OverflowError):
        raise ModelRoutingConfigError("max_cost_usd must be an amount in US dollars") from None
    if amount == 0:
        return None
    if not math.isfinite(amount) or amount < 0 or amount > MAX_COST_USD_LIMIT:
        raise ModelRoutingConfigError(f"max_cost_usd must be above 0 and at most {MAX_COST_USD_LIMIT}")
    return amount


def _unpriced_message(provider: str, model: str) -> str:
    return (
        f"max_cost_usd needs models with a known price, and {provider}/{model} has none. "
        "Use max_total_tokens for this model instead"
    )


def check_routing_config(config: Optional[Dict[str, Any]]) -> None:
    """Raise ModelRoutingConfigError if the config's fallback or a budget is unusable."""
    config = config or {}
    fallback = parse_fallback_model(config.get("fallback_model"))
    parse_token_budget(config.get("max_total_tokens"))
    if parse_cost_budget(config.get("max_cost_usd")) is None:
        return
    models = [(config.get("llm_provider"), config.get("model_name"))]
    if fallback is not None:
        models.append((fallback.llm_provider, fallback.model_name))
    for provider, model in models:
        if provider and model and not has_known_cost(provider_key(provider), model):
            raise ModelRoutingConfigError(_unpriced_message(provider, model))


def should_fall_back(error: BaseException) -> bool:
    return isinstance(error, LLMError) and not isinstance(error, LLMValidationError)


class RunModels:
    """The LLM service for one run, with the agent's fallback model and budgets."""

    def __init__(self, llm_service, fallback_config=None, fallback_credentials=None,
                 max_total_tokens: Optional[int] = None, max_cost_usd: Optional[float] = None):
        self._llm = llm_service
        self._fallback_config = fallback_config  # an AgentConfig for the fallback model
        self._fallback_credentials = fallback_credentials
        self.max_total_tokens = max_total_tokens
        self.max_cost_usd = max_cost_usd
        self.used_tokens = 0
        # Run cost in the providers' price units (USD); None once any call had no price.
        self._cost: Optional[float] = 0.0
        self.fallback: Optional[Dict[str, str]] = None  # set once the run switched

    # The two entry points the executor and tool selection use.

    async def generate(self, messages, agent_config, tools=None, tool_choice=None,
                       credentials=None) -> LLMResponse:
        async def call(config, creds):
            return await self._llm.generate(
                messages, config, tools=tools, tool_choice=tool_choice, credentials=creds
            )
        return await self._route(call, agent_config, credentials)

    async def generate_response(self, messages: List[Dict[str, Any]], agent_config, stream: bool = False,
                                credentials=None) -> LLMResponse:
        async def call(config, creds):
            return await self._llm.generate_response(messages, config, stream=stream, credentials=creds)
        return await self._route(call, agent_config, credentials)

    def __getattr__(self, name):
        # Anything else (stats, provider lists) is the plain service's.
        return getattr(self._llm, name)

    # ------------------------------------------------------------------

    def _check_budget(self, agent_config) -> None:
        """Raise if a budget doesn't allow a call to this model to start."""
        if self.max_total_tokens is not None and self.used_tokens >= self.max_total_tokens:
            raise TokenBudgetExceeded(self.used_tokens, self.max_total_tokens)
        if self.max_cost_usd is None:
            return
        if self._cost is None:
            raise CostUnknown("Cost budget can't be checked: an earlier model call of the run reported no cost")
        if self._cost >= self.max_cost_usd:
            raise CostBudgetExceeded(self._cost, self.max_cost_usd)
        provider = getattr(agent_config.llm_provider, "value", agent_config.llm_provider)
        if not has_known_cost(provider_key(provider), agent_config.model):
            raise CostUnknown(_unpriced_message(provider, agent_config.model))

    def _count(self, response: LLMResponse) -> LLMResponse:
        usage = getattr(response, "usage", None)
        self.used_tokens += int(getattr(usage, "total_tokens", 0) or 0)
        self.add_cost(getattr(usage, "cost", None))
        raise_if_no_answer(response)  # after counting: the call was paid for
        return response

    @property
    def used_cost(self) -> Optional[float]:
        """Summed cost of the run's model calls, or None if any call had no known price."""
        return self._cost

    def add_cost(self, cost: Optional[float]) -> None:
        """Add one call's cost."""
        if cost is None or self._cost is None:
            self._cost = None
        else:
            self._cost += float(cost)

    def spent(self) -> Dict[str, Any]:
        """What the run has used so far, to keep while it is paused."""
        return {"tokens": self.used_tokens, "cost": self._cost}

    def add_spent(self, spent: Dict[str, Any]) -> None:
        """Count what the run used before it paused."""
        self.used_tokens += int(spent.get("tokens") or 0)
        self.add_cost(spent.get("cost"))

    def _fallback_for(self, agent_config):
        """The caller's config with the fallback model swapped in (other settings kept)."""
        return agent_config.model_copy(update={
            "model": self._fallback_config.model,
            "llm_provider": self._fallback_config.llm_provider,
        })

    async def _route(self, call, agent_config, credentials) -> LLMResponse:
        if self.fallback is not None:
            return await self._call_fallback(call, agent_config)
        self._check_budget(agent_config)
        try:
            return self._count(await call(agent_config, credentials))
        except Exception as e:
            if self._fallback_config is None or not should_fall_back(e):
                raise
            primary = f"{getattr(agent_config.llm_provider, 'value', agent_config.llm_provider)}/{agent_config.model}"
            target = f"{self._fallback_config.llm_provider}/{self._fallback_config.model}"
            logger.warning(f"[MODEL-ROUTER] {primary} failed ({e}); using fallback model {target}")
            self.fallback = {"from": primary, "to": target, "reason": str(e)[:500]}
            return await self._call_fallback(call, agent_config)

    async def _call_fallback(self, call, agent_config) -> LLMResponse:
        config = self._fallback_for(agent_config)
        self._check_budget(config)
        return self._count(await call(config, self._fallback_credentials))
