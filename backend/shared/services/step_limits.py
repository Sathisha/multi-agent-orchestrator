"""An agent step's timeout and retries in a workflow (the node's ``config``).

    "timeout": 90          seconds one attempt may take; empty or 0: no limit of its own
    "retryAttempts": 2     how often a failed attempt is repeated (0 to 5)
    "retryDelay": 5        seconds to wait before each repeat (0 to 60)

The workflow run's own time limit applies on top. How an attempt is repeated
without repeating tool calls: AgentExecutorService.retry_step.
"""

import math
from dataclasses import dataclass
from typing import Any, Dict, Optional

MAX_RETRIES = 5
MAX_RETRY_DELAY_SECONDS = 60
DEFAULT_RETRY_DELAY_SECONDS = 1


class StepLimitsError(ValueError):
    """``timeout``, ``retryAttempts`` or ``retryDelay`` is not usable."""


@dataclass(frozen=True)
class StepLimits:
    timeout_seconds: Optional[float] = None
    retries: int = 0
    retry_delay_seconds: float = DEFAULT_RETRY_DELAY_SECONDS


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def parse_step_limits(config: Optional[Dict[str, Any]]) -> StepLimits:
    config = config or {}
    timeout = config.get("timeout")
    if timeout in (None, "") or (_is_number(timeout) and timeout == 0):
        timeout = None
    elif not _is_number(timeout) or timeout < 1:
        raise StepLimitsError("timeout must be at least 1 second, or empty for no limit")

    retries = config.get("retryAttempts")
    if retries in (None, ""):
        retries = 0
    if not _is_number(retries) or retries != int(retries) or not 0 <= retries <= MAX_RETRIES:
        raise StepLimitsError(f"retryAttempts must be a whole number from 0 to {MAX_RETRIES}")

    delay = config.get("retryDelay")
    if delay in (None, ""):
        delay = DEFAULT_RETRY_DELAY_SECONDS
    if not _is_number(delay) or not 0 <= delay <= MAX_RETRY_DELAY_SECONDS:
        raise StepLimitsError(f"retryDelay must be a number of seconds from 0 to {MAX_RETRY_DELAY_SECONDS}")
    return StepLimits(timeout, int(retries), delay)
