"""Tokens, dated price assumptions, and cost per case. All arithmetic, no model.

Prices come from config/prices.toml. They are a dated teaching assumption, not a quote.
Cost per usable suggestion divides by suggestions with status OK, so a run that spends money
on answers nobody can use looks worse here than a cheap run that works.
"""

import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from meridian_workbench.ai_client import CAP_REACHED
from meridian_workbench.config import Settings
from meridian_workbench.eligibility import SKIPPED_SHORT


@dataclass(frozen=True)
class PriceTable:
    as_of: str
    currency: str
    per_million: dict[str, tuple[float, float]]  # model -> (input price, output price)


def load_prices(path: Path) -> PriceTable:
    with open(path, "rb") as f:
        raw = tomllib.load(f)
    models = {
        name: (float(m["input_per_million_tokens"]), float(m["output_per_million_tokens"]))
        for name, m in raw["models"].items()
    }
    return PriceTable(str(raw["as_of"]), str(raw["currency"]), models)


def token_cost(
    prices: PriceTable, model: str, input_tokens: int, output_tokens: int
) -> float | None:
    """Money for these tokens, or None when the table has no price for this model."""
    if model not in prices.per_million:
        return None
    price_in, price_out = prices.per_million[model]
    return (input_tokens * price_in + output_tokens * price_out) / 1_000_000


def _ratio(total: float | None, count: int) -> float | None:
    return None if total is None or count == 0 else round(total / count, 8)


def build_cost_report(
    batch_id: str,
    settings: Settings,
    prices: PriceTable,
    flagged: list[dict[str, Any]],
    cases_total: int,
    model_calls: int,
) -> dict[str, Any]:
    """Count what each flagged case cost. `flagged` holds the result rows that were flagged."""
    suggestions = [r["suggestion"] for r in flagged if r["suggestion"] is not None]
    modes = [s["meta"]["mode"] if s["meta"] else None for s in suggestions]
    input_tokens = sum(s["meta"]["input_tokens"] for s in suggestions if s["meta"])
    output_tokens = sum(s["meta"]["output_tokens"] for s in suggestions if s["meta"])
    live = settings.ai_mode == "live"
    cost = token_cost(prices, settings.model, input_tokens, output_tokens) if live else 0.0
    usable = sum(1 for s in suggestions if s["status"] == "OK")
    answered_live = sum(
        1
        for s in suggestions
        if s["meta"] and s["meta"]["mode"] == "live" and s["meta"]["finish_reason"] != "unavailable"
    )
    avg_per_call = _ratio(cost, answered_live) if live else None
    cache_hits = sum(1 for m in modes if m == "cached")
    return {
        "batch_id": batch_id,
        "ai_mode": settings.ai_mode,
        "model": settings.model,
        "price_table": {"as_of": prices.as_of, "currency": prices.currency, "kind": "assumption"},
        "cases_total": cases_total,
        "flagged": len(flagged),
        "answered_by_model": answered_live,
        "model_calls": model_calls,  # includes repair calls
        "cache_hits": cache_hits,
        "skipped_short_note": sum(
            1 for s in suggestions if s["status"] == "ABSTAINED" and s["reason"] == SKIPPED_SHORT
        ),
        "skipped_by_cap": sum(
            1 for s in suggestions if s["status"] == "UNAVAILABLE" and s["reason"] == CAP_REACHED
        ),
        "usable_suggestions": usable,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost": None if cost is None else round(cost, 6),
        "cost_per_processed_case": _ratio(cost, cases_total),
        "cost_per_usable_suggestion": _ratio(cost, usable),
        # An estimate: each cache hit is priced at the average live answer of this run.
        "estimated_cost_avoided_by_cache": None
        if avg_per_call is None
        else round(avg_per_call * cache_hits, 6),
    }
