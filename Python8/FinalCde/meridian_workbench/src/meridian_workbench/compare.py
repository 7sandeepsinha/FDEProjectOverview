"""Compare rule-only and AI-assisted answers on the SAME golden set: python -m ...compare.

Fewer model calls are good only if quality holds. So every strategy is scored on the same
cases with the same measures, and the table shows calls, tokens and cost beside quality.
The AI strategies use the demo model, which replays the recorded answers, so the run needs no
key and costs nothing. Cost uses the dated teaching prices in config/prices.toml.
"""

import sys
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from meridian_workbench.ai_client import CallBudget, SuggestionCache, get_suggestion
from meridian_workbench.batch import write_json_atomic
from meridian_workbench.config import Settings, load_settings
from meridian_workbench.cost import load_prices, token_cost
from meridian_workbench.demo_model import demo_model
from meridian_workbench.domain import IssueFamily, SuggestionStatus
from meridian_workbench.golden import GoldenItem, load_golden
from meridian_workbench.rules import needs_attention

# First match wins. A plain table: no model, no learning, and nothing tuned to one note.
KEYWORDS: tuple[tuple[str, IssueFamily], ...] = (
    ("address", IssueFamily.ADDRESS_CONFIRMATION),
    ("stock", IssueFamily.STOCK_SHORTAGE),
    ("backorder", IssueFamily.STOCK_SHORTAGE),
    ("delay", IssueFamily.CARRIER_DELAY),
    ("damag", IssueFamily.DAMAGED_IN_TRANSIT),
    ("crushed", IssueFamily.DAMAGED_IN_TRANSIT),
    ("not home", IssueFamily.FAILED_DELIVERY_ATTEMPT),
    ("unreachable", IssueFamily.FAILED_DELIVERY_ATTEMPT),
)


def keyword_family(text: str) -> IssueFamily | None:
    lowered = text.lower()
    for word, family in KEYWORDS:
        if word in lowered:
            return family
    return None


@dataclass
class Score:
    name: str
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    answered_right: int = 0  # should be answered, and the family is acceptable
    answered_wrong: int = 0  # should be answered, and the family is wrong
    unanswered: int = 0  # should be answered, and nothing useful came back
    abstained_right: int = 0  # should abstain, and no family was given
    invented: int = 0  # should abstain, and a family was given


def _score_one(score: Score, item: GoldenItem, family: IssueFamily | None, usable: bool) -> None:
    if item.should_abstain:
        if family is None:
            score.abstained_right += 1
        else:
            score.invented += 1
    elif family is None or not usable:
        score.unanswered += 1
    elif family in item.acceptable_issue_families:
        score.answered_right += 1
    else:
        score.answered_wrong += 1


def score_rule_only(items: list[GoldenItem]) -> Score:
    score = Score("rule_only")
    for item in items:
        _score_one(score, item, keyword_family(item.note.text), True)
    return score


def score_ai(name: str, items: list[GoldenItem], settings: Settings) -> Score:
    """Run the demo model over the items with the given controls and score what comes back."""
    score = Score(name)
    cache = SuggestionCache(settings.cache_path)
    budget = CallBudget(settings.max_calls_per_run)
    for item in items:
        s = get_suggestion(
            item.case.case_id, item.note, settings, demo_model, cache=cache, budget=budget
        )
        usable = s.status in (SuggestionStatus.OK, SuggestionStatus.ABSTAINED)
        if s.meta and s.meta.mode == "live":
            score.input_tokens += s.meta.input_tokens
            score.output_tokens += s.meta.output_tokens
        _score_one(score, item, s.issue_family, usable)
    score.calls = budget.used
    return score


def run_compare(settings: Settings, items: list[GoldenItem]) -> dict[str, Any]:
    reach_model = [i for i in items if needs_attention(i.case, settings.batch_date).needs_attention]
    prices = load_prices(settings.prices_path)
    base = replace(settings, ai_mode="live", api_key="demo-key")
    strategies = [
        score_rule_only(reach_model),
        score_ai("ai_every_note", reach_model, _fresh(replace(base, min_note_words=0))),
        score_ai("ai_skip_short", reach_model, _fresh(replace(base, min_note_words=3))),
        score_ai(
            "ai_skip_short_cap_6",
            reach_model,
            _fresh(replace(base, min_note_words=3, max_calls_per_run=6)),
        ),
    ]
    rows = []
    for s in strategies:
        cost = token_cost(prices, settings.model, s.input_tokens, s.output_tokens) or 0.0
        good = s.answered_right + s.abstained_right
        rows.append(
            {
                "strategy": s.name,
                "cases": len(reach_model),
                "model_calls": s.calls,
                "input_tokens": s.input_tokens,
                "output_tokens": s.output_tokens,
                "cost": round(cost, 6),
                "answered_right": s.answered_right,
                "answered_wrong": s.answered_wrong,
                "unanswered": s.unanswered,
                "abstained_right": s.abstained_right,
                "invented": s.invented,
                "good_outcomes": good,
                "cost_per_good_outcome": round(cost / good, 6) if good else None,
            }
        )
    return {
        "eval_cases": len(reach_model),
        "price_as_of": prices.as_of,
        "token_counts": "estimated from text length by the demo model",
        "strategies": rows,
    }


def _fresh(settings: Settings) -> Settings:
    """Give each strategy its own empty folder, so none borrows another's cached answers."""
    return replace(settings, output_dir=Path(tempfile.mkdtemp(prefix="compare-")))


def main() -> int:
    settings = load_settings()
    items = load_golden(settings.golden_dir / "golden_set.json")
    report = run_compare(settings, items)
    settings.output_dir.mkdir(exist_ok=True)
    write_json_atomic(settings.output_dir / "compare_report.json", report)
    print(
        f"{report['eval_cases']} golden cases reach the model; prices as of {report['price_as_of']}"
    )
    columns = ["strategy", "calls", "right", "wrong", "missed", "abstain", "invented", "cost"]
    widths = [21, 6, 7, 7, 8, 9, 9, 10]
    print(
        "".join(
            f"{n:<{w}}" if i == 0 else f"{n:>{w}}" for i, (n, w) in enumerate(zip(columns, widths))
        )
    )
    for r in report["strategies"]:
        values = [
            r["strategy"],
            r["model_calls"],
            r["answered_right"],
            r["answered_wrong"],
            r["unanswered"],
            r["abstained_right"],
            r["invented"],
            f"{r['cost']:.6f}",
        ]
        print(
            "".join(
                f"{v:<{w}}" if i == 0 else f"{v:>{w}}"
                for i, (v, w) in enumerate(zip(values, widths))
            )
        )
    for r in report["strategies"]:
        print(f"{r['strategy']}: {r['good_outcomes']} good outcomes of {r['cases']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
