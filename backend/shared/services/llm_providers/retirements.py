"""When OpenAI shuts models down, so saved agents that use them can be flagged first.

From https://developers.openai.com/api/docs/deprecations, checked on 2026-12-24.
From its shutdown date on, every call to a model fails. When OpenAI announces
more, add rows; keep past ones, because agents saved with those models still exist.
Fine-tuned models shut down with their base model. Other providers are not covered.
"""

import re
from dataclasses import dataclass
from datetime import date
from typing import Dict, Optional


@dataclass(frozen=True)
class Retirement:
    shutdown_date: date
    replacement: str  # the model OpenAI recommends instead

    def is_shut_down(self, day: date) -> bool:
        return day >= self.shutdown_date


_OCT_2026 = date(2026, 10, 23)
_DEC_2026 = date(2026, 12, 11)
_JAN_2027 = date(2027, 1, 14)
_APR_2027 = date(2027, 4, 1)

OPENAI_RETIREMENTS: Dict[str, Retirement] = {
    "gpt-3.5-turbo": Retirement(_OCT_2026, "gpt-5.6-terra"),
    "gpt-4": Retirement(_OCT_2026, "gpt-5.6-sol"),
    "gpt-4-0613": Retirement(_OCT_2026, "gpt-5.6-sol"),
    "gpt-4-1106-preview": Retirement(_OCT_2026, "gpt-5.6-sol"),
    "gpt-4-turbo": Retirement(_OCT_2026, "gpt-5.6-sol"),
    "gpt-4o-2024-05-13": Retirement(_OCT_2026, "gpt-5.6-sol"),
    "gpt-4.1-nano": Retirement(_OCT_2026, "gpt-5.6-luna"),
    "o1": Retirement(_OCT_2026, "gpt-5.6-sol"),
    "o1-pro": Retirement(_OCT_2026, "gpt-5.6-sol"),
    "o3-mini": Retirement(_OCT_2026, "gpt-5.6-sol"),
    "o4-mini": Retirement(_OCT_2026, "gpt-5.6-terra"),
    "gpt-5": Retirement(_DEC_2026, "gpt-6.2-sol"),
    "gpt-5-mini": Retirement(_DEC_2026, "gpt-6.1-terra"),
    "gpt-5-nano": Retirement(_DEC_2026, "gpt-6-luna"),
    "gpt-5-pro": Retirement(_DEC_2026, "gpt-6.2-sol"),
    "o3": Retirement(_DEC_2026, "gpt-6.2-sol"),
    "o3-pro": Retirement(_DEC_2026, "gpt-6.2-sol"),
    "gpt-4o": Retirement(_JAN_2027, "gpt-6-luna"),
    "gpt-4o-mini": Retirement(_JAN_2027, "gpt-6-luna"),
    "gpt-4.1": Retirement(_JAN_2027, "gpt-6-luna"),
    "gpt-4.1-mini": Retirement(_JAN_2027, "gpt-6-luna"),
    "gpt-5.1": Retirement(_APR_2027, "gpt-6.2-sol"),
    "gpt-5.4-nano": Retirement(_APR_2027, "gpt-6-luna"),
}

_FINE_TUNED = re.compile(r"^ft:([^:]+)(:.*)?$")
_SNAPSHOT = re.compile(r"-(\d{4}-\d{2}-\d{2}|0125)$")


def find_retirement(provider: str, model: str) -> Optional[Retirement]:
    """The announced shutdown of a model, of a dated snapshot or of a fine-tuned version, or None.

    ``provider`` is a provider id ("openai"). Names must match exactly:
    "gpt-4o-audio" does not shut down with "gpt-4o".
    """
    if provider != "openai":
        return None
    name = _FINE_TUNED.sub(r"\1", (model or "").strip().lower())
    return OPENAI_RETIREMENTS.get(name) or OPENAI_RETIREMENTS.get(_SNAPSHOT.sub("", name))
