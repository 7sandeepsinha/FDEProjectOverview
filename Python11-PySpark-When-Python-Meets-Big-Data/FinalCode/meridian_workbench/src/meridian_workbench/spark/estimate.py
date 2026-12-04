"""How many model calls would this run make, and what would they cost? Arithmetic only.

Spark computes two numbers (how many candidates, how many note characters). The driver does the
rest. Token counts are estimated as text length divided by four, the way demo_model.py counts
them, and prices come from config/prices.toml, which is a dated assumption and not a quote.
"""

import json
from dataclasses import dataclass
from pathlib import Path

from meridian_workbench.cost import PriceTable, token_cost
from meridian_workbench.domain import SourceEvidence
from meridian_workbench.prompt_contract import get_prompt


@dataclass(frozen=True)
class CostEstimate:
    model: str
    prompt_version: str
    candidates: int
    input_tokens: int
    typical_output_tokens: int
    capped_output_tokens: int
    typical_cost: float | None
    ceiling_cost: float | None
    price_as_of: str


def prompt_fixed_chars(version: str) -> int:
    """Characters in the prompt around the note: the instructions and the key list."""
    return len(get_prompt(version).render(SourceEvidence("N-01", "C-1", "")))


def typical_reply_tokens(recorded: Path) -> int:
    """The average recorded reply, in estimated tokens. Real replies we have, not a guess."""
    replies = json.loads(recorded.read_text(encoding="utf-8")).values()
    sizes = [len(json.dumps(reply)) // 4 for reply in replies]
    return round(sum(sizes) / len(sizes))


def estimate_cost(
    *,
    candidates: int,
    note_chars: int,
    prompt_version: str,
    model: str,
    prices: PriceTable,
    typical_output_tokens: int,
    max_output_tokens: int,
) -> CostEstimate:
    input_tokens = (candidates * prompt_fixed_chars(prompt_version) + note_chars) // 4
    typical = token_cost(prices, model, input_tokens, candidates * typical_output_tokens)
    ceiling = token_cost(prices, model, input_tokens, candidates * max_output_tokens)
    return CostEstimate(
        model=model,
        prompt_version=prompt_version,
        candidates=candidates,
        input_tokens=input_tokens,
        typical_output_tokens=typical_output_tokens,
        capped_output_tokens=max_output_tokens,
        typical_cost=None if typical is None else round(typical, 6),
        ceiling_cost=None if ceiling is None else round(ceiling, 6),
        price_as_of=prices.as_of,
    )
