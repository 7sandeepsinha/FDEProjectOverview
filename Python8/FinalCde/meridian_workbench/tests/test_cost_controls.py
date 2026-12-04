"""Cost controls: eligibility before a call, a cap on calls, safe reuse, and visible cost.

Every test uses a fake model. A "call" is counted by the fake, not by trusting the code.
"""

import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from fakes import GOOD, NOTE, reply, scripted
from meridian_workbench import ai_client
from meridian_workbench.ai_client import (
    CAP_REACHED,
    CallBudget,
    SuggestionCache,
    cache_key,
    get_suggestion,
)
from meridian_workbench.compare import keyword_family, run_compare
from meridian_workbench.config import Settings, load_settings
from meridian_workbench.cost import PriceTable, build_cost_report, token_cost
from meridian_workbench.domain import IssueFamily, SourceEvidence, SuggestionStatus
from meridian_workbench.eligibility import SKIPPED_SHORT, skip_reason
from meridian_workbench.golden import load_golden
from meridian_workbench.pipeline import run_batch

pytestmark = pytest.mark.unit

PRICES = PriceTable("2026-11-04", "USD", {"test-model": (1.0, 5.0)})


def note(note_id: str, text: str) -> SourceEvidence:
    return SourceEvidence(note_id, "C-1002", text)


# ---- eligibility: decided in Python, before any call ----


def test_short_notes_are_skipped_and_long_ones_are_not() -> None:
    assert skip_reason(note("N-1", "see previous"), 3) == SKIPPED_SHORT
    assert skip_reason(note("N-1", "Held at depot awaiting address"), 3) is None
    assert skip_reason(note("N-1", "see previous"), 0) is None  # 0 switches the check off


def test_a_skipped_note_makes_no_call(settings_for: Callable[..., Settings]) -> None:
    caller, prompts = scripted(reply(GOOD))
    s = get_suggestion(
        "C-1002", note("N-9", "see previous"), settings_for(min_note_words=3), caller
    )
    assert prompts == []
    assert s.status is SuggestionStatus.ABSTAINED
    assert s.reason == SKIPPED_SHORT
    assert s.meta is not None and s.meta.mode == "skipped" and s.meta.input_tokens == 0


def test_recorded_mode_ignores_the_controls() -> None:
    recorded = replace(load_settings(), ai_mode="recorded", min_note_words=50, max_calls_per_run=1)
    budget = CallBudget(1)
    s = get_suggestion("C-1002", NOTE, recorded, budget=budget)
    assert s.meta is not None and s.meta.mode == "recorded"
    assert budget.used == 0


# ---- the call cap ----


def test_the_cap_stops_calls_and_says_why(settings_for: Callable[..., Settings]) -> None:
    caller, prompts = scripted(reply(GOOD))
    settings = settings_for(max_calls_per_run=2)
    budget = CallBudget(settings.max_calls_per_run)
    cache = SuggestionCache(settings.cache_path)
    notes = [note(f"N-{i}", f"Held at depot awaiting address {i}") for i in range(4)]
    results = [
        get_suggestion("C-1002", n, settings, caller, cache=cache, budget=budget) for n in notes
    ]
    assert len(prompts) == 2
    assert [r.status for r in results[2:]] == [SuggestionStatus.UNAVAILABLE] * 2
    assert results[2].reason == CAP_REACHED
    assert budget.skipped_by_cap == 2


def test_a_cache_hit_does_not_use_the_cap(settings_for: Callable[..., Settings]) -> None:
    caller, prompts = scripted(reply(GOOD))
    settings = settings_for(max_calls_per_run=1)
    cache = SuggestionCache(settings.cache_path)
    first, second = CallBudget(1), CallBudget(1)
    get_suggestion("C-1002", NOTE, settings, caller, cache=cache, budget=first)
    again = get_suggestion("C-1002", NOTE, settings, caller, cache=cache, budget=second)
    assert len(prompts) == 1 and second.used == 0
    assert again.meta is not None and again.meta.mode == "cached"


# ---- reuse only when everything that matters matches ----


@pytest.mark.regression
@pytest.mark.parametrize(
    "change",
    [
        {"model": "another-model"},
        {"prompt_version": "v3"},
        {"max_tokens": 999},
    ],
)
def test_a_changed_setting_gives_a_different_cache_key(change: dict[str, Any]) -> None:
    base = load_settings()
    assert cache_key(NOTE, base) != cache_key(NOTE, replace(base, **change))


@pytest.mark.regression
def test_an_edited_note_is_not_answered_from_the_old_cache(
    settings_for: Callable[..., Settings],
) -> None:
    """Before Class 8 the key was note id + model + prompt version, so an edited note kept its
    old answer. The prompt hash in the key fixes that."""
    caller, prompts = scripted(reply(GOOD))
    settings = settings_for()
    get_suggestion(
        "C-1002", note("N-01", "Held at depot awaiting address confirmation"), settings, caller
    )
    get_suggestion(
        "C-1002", note("N-01", "Held at depot awaiting address confirmation"), settings, caller
    )
    assert len(prompts) == 1  # same text: reused
    get_suggestion(
        "C-1002", note("N-01", "Held at depot, awaiting a new address"), settings, caller
    )
    assert len(prompts) == 2  # edited text: asked again


def test_a_reworded_prompt_gives_a_different_cache_key(monkeypatch: pytest.MonkeyPatch) -> None:
    before = cache_key(NOTE, load_settings())
    monkeypatch.setattr(ai_client, "build_prompt", lambda note: "a new wording " + note.text)
    assert cache_key(NOTE, load_settings()) != before


def test_the_cache_key_holds_no_note_text() -> None:
    key = cache_key(NOTE, load_settings())
    assert "depot" not in key and NOTE.text not in key


def test_the_cache_is_saved_on_flush_not_on_every_put(tmp_path: Path) -> None:
    path = tmp_path / "cache.json"
    cache = SuggestionCache(path)
    cache.put("a", "1")
    cache.put("b", "2")
    assert not path.exists()
    cache.flush()
    assert json.loads(path.read_text("utf-8")) == {"a": "1", "b": "2"}
    cache.flush()  # nothing new: no second write needed
    assert cache.dirty is False


# ---- batch identity: a setting that changes answers changes the batch ----


def test_cost_settings_change_the_batch_id_only_in_live_mode(
    data_dir: Path, settings_for: Callable[..., Settings]
) -> None:
    """Recorded answers do not depend on the cap, so a recorded batch keeps its ID."""
    live_a = run_batch(data_dir, settings_for(max_calls_per_run=0), scripted(reply(GOOD))[0])
    live_b = run_batch(data_dir, settings_for(max_calls_per_run=1), scripted(reply(GOOD))[0])
    assert live_a["batch_id"] != live_b["batch_id"]

    recorded = {"ai_mode": "recorded", "api_key": None}
    rec_a = run_batch(data_dir, settings_for(max_calls_per_run=0, **recorded))
    rec_b = run_batch(data_dir, settings_for(max_calls_per_run=7, **recorded))
    assert rec_a["batch_id"] == rec_b["batch_id"]


# ---- cost arithmetic ----


def test_token_cost_is_tokens_times_price_per_million() -> None:
    assert token_cost(PRICES, "test-model", 1_000_000, 200_000) == pytest.approx(1.0 + 1.0)
    assert token_cost(PRICES, "unknown-model", 10, 10) is None


def test_cost_report_divides_by_cases_and_by_usable_suggestions(
    settings_for: Callable[..., Settings],
) -> None:
    def flagged(status: str, mode: str, tokens_in: int, tokens_out: int) -> dict[str, object]:
        meta = {
            "mode": mode,
            "input_tokens": tokens_in,
            "output_tokens": tokens_out,
            "finish_reason": "end_turn",
        }
        return {"suggestion": {"status": status, "reason": None, "meta": meta}}

    rows = [
        flagged("OK", "live", 1_000_000, 0),
        flagged("INVALID_REPLY", "live", 1_000_000, 0),
        flagged("OK", "cached", 0, 0),
    ]
    settings = settings_for(model="test-model")
    report = build_cost_report("B-x", settings, PRICES, rows, 10, 2)
    assert report["cost"] == 2.0
    assert report["cost_per_processed_case"] == 0.2
    assert report["usable_suggestions"] == 2
    assert report["cost_per_usable_suggestion"] == 1.0
    assert report["cache_hits"] == 1
    assert report["answered_by_model"] == 2
    assert report["estimated_cost_avoided_by_cache"] == 1.0  # one hit, priced at the live average


def test_a_live_batch_writes_a_cost_report_with_the_cap_visible(
    data_dir: Path, settings_for: Callable[..., Settings]
) -> None:
    settings = settings_for(max_calls_per_run=1)
    caller, prompts = scripted(reply(GOOD))
    summary = run_batch(data_dir, settings, caller)
    path = settings.output_dir / "batches" / summary["batch_id"] / "cost_report.json"
    report = json.loads(path.read_text("utf-8"))
    assert report["model_calls"] == len(prompts) == 1
    assert report["skipped_by_cap"] >= 1
    assert report["price_table"]["kind"] == "assumption"


# ---- comparing strategies on the same cases ----


def test_keyword_family_is_a_plain_lookup() -> None:
    assert keyword_family("Out of stock until next week") is IssueFamily.STOCK_SHORTAGE
    assert keyword_family("Customer asking about parcel") is None


def test_a_lower_call_cap_never_hides_a_quality_loss() -> None:
    settings = load_settings()
    report = run_compare(settings, load_golden(settings.golden_dir / "golden_set.json"))
    by_name = {r["strategy"]: r for r in report["strategies"]}
    every, capped = by_name["ai_every_note"], by_name["ai_skip_short_cap_6"]
    assert capped["model_calls"] < every["model_calls"]
    assert capped["good_outcomes"] < every["good_outcomes"]  # fewer calls, and the table shows it
    assert by_name["ai_skip_short"]["good_outcomes"] == every["good_outcomes"]  # skipping is free
    assert by_name["rule_only"]["model_calls"] == 0
