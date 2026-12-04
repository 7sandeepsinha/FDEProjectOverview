"""The AI step: python -m meridian_workbench.enrich --run <batch>/current

It starts only after the Spark job has finished and written a manifest. It reads the bounded
review_candidates table (pyarrow, no Spark), asks the existing client (Class 9 async path, Class 8
cache and cap) one question per candidate, and writes what came back into its own files:

  ai/suggestions.json     every suggestion, with status, evidence, tokens, cost and latency
  ai/review_queue.csv     every case a person must look at, and why
  ai/ai_report.json       counts, tokens, cost and latency for the whole step
  ai/operator_rows.json   a display copy, facts beside suggestion. Derived: never a source.

Facts stay in curated/ and are never opened for writing here. A suggestion is a suggestion.
"""

import argparse
import csv
import json
import statistics
import time
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from meridian_workbench.ai_client import CallBudget, SuggestionCache
from meridian_workbench.async_ai import Answer, SuggestRequest, suggest_batch
from meridian_workbench.config import Settings, load_settings
from meridian_workbench.cost import load_prices, token_cost
from meridian_workbench.domain import CallMetadata, SourceEvidence, SuggestionStatus
from meridian_workbench.gateway import Caller
from meridian_workbench.results import suggestion_to_dict
from meridian_workbench.run_files import read_rows, table_facts, write_json

REVIEW_COLUMNS = [
    "case_id",
    "note_id",
    "status",
    "reason",
    "days_overdue",
    "case_source",
    "case_row",
]


NO_META = CallMetadata("none", "", "", 0, 0, "none")


def meta_of(answer: Answer) -> CallMetadata:
    return answer.suggestion.meta or NO_META


class RunNotTrusted(RuntimeError):
    """The run has no manifest, or its tables do not match it. Nothing is read from it."""


def load_trusted_candidates(run: Path) -> list[dict[str, Any]]:
    """The candidates of a finished, unchanged run. Anything else is refused, with the reason."""
    manifest_path = run / "manifest.json"
    if not manifest_path.is_file():
        raise RunNotTrusted(f"{run} has no manifest.json: the Spark job did not finish")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if table_facts(run) != manifest["tables"]:
        raise RunNotTrusted(f"{run} does not match its manifest: a table changed after the job")
    rows = read_rows(run / "review_candidates")
    # Do not trust file order: the oldest problems come first, whatever the part file says.
    return sorted(rows, key=lambda r: (-r["days_overdue"], r["case_id"]))


def review_of(status: SuggestionStatus, review_required: bool, reason: str | None) -> str | None:
    """None means no person is needed. Otherwise the reason a person must look, in fixed words."""
    if status is SuggestionStatus.OK:
        return "the model asked for a review" if review_required else None
    if status is SuggestionStatus.ABSTAINED:
        return f"abstained: {reason}"
    if status is SuggestionStatus.INVALID_REPLY:
        return "invalid reply: " + (reason or "").removeprefix("reply: ")
    return f"no answer: {reason}"


def percentile(values: Sequence[int], share: float) -> int:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(share * len(ordered)))] if ordered else 0


def enrich_run(
    run: Path,
    settings: Settings,
    caller: Caller,
    *,
    simulated: bool,
    candidates: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    rows = candidates if candidates is not None else load_trusted_candidates(run)
    requests = [
        SuggestRequest(r["case_id"], SourceEvidence(r["note_id"], r["case_id"], r["note_text"]))
        for r in rows
    ]
    cache = SuggestionCache(run.parent / "suggestion_cache.json")
    budget = CallBudget(settings.max_calls_per_run)
    start = time.perf_counter()
    answers: list[Answer] = suggest_batch(
        requests, settings, caller=caller, acaller=None, cache=cache, budget=budget
    )
    seconds = time.perf_counter() - start
    cache.flush()
    prices = load_prices(settings.prices_path)

    suggestions: list[dict[str, Any]] = []
    queue: list[dict[str, Any]] = []
    view: list[dict[str, Any]] = []
    for row, answer in zip(rows, answers, strict=True):
        s = answer.suggestion
        meta = meta_of(answer)
        cost = token_cost(prices, meta.model, meta.input_tokens, meta.output_tokens) or 0.0
        why = review_of(s.status, s.review_required, s.reason)
        record = suggestion_to_dict(s)
        record.update(
            {
                "latency_ms": answer.latency_ms,
                "cost_usd": round(cost, 6),
                "case_source": row["source"],
                "case_row": row["row_number"],
                "review": "HUMAN_REVIEW" if why else "NONE_NEEDED",
            }
        )
        suggestions.append(record)
        if why:
            queue.append(
                {
                    "case_id": s.case_id, "note_id": s.source_note_id, "status": str(s.status),
                    "reason": why, "days_overdue": row["days_overdue"],
                    "case_source": row["source"], "case_row": row["row_number"],
                }
            )  # fmt: skip
        view.append(
            {
                "case_id": s.case_id, "days_overdue": row["days_overdue"],
                "shipment_state": row["shipment_state"], "note_id": row["note_id"],
                "note_text": row["note_text"], "status": str(s.status),
                "issue_family": record["issue_family"], "evidence_span": s.evidence_span,
                "review": record["review"], "review_reason": why,
            }
        )  # fmt: skip

    live = [a for a in answers if meta_of(a).mode == "live"]
    in_tokens = sum(meta_of(a).input_tokens for a in answers)
    out_tokens = sum(meta_of(a).output_tokens for a in answers)
    total_cost = sum(r["cost_usd"] for r in suggestions)
    latencies = [a.latency_ms for a in live]
    by_status: dict[str, int] = {}
    for sug in suggestions:
        by_status[sug["status"]] = by_status.get(sug["status"], 0) + 1
    report: dict[str, Any] = {
        "simulated": simulated,
        "model": settings.model,
        "prompt_version": settings.prompt_version,
        "candidates": len(rows),
        "by_status": dict(sorted(by_status.items())),
        "calls_made": budget.used,
        "reused_from_cache": sum(meta_of(a).mode == "cached" for a in answers),
        "skipped_by_cap": budget.skipped_by_cap,
        "cap": settings.max_calls_per_run,
        "input_tokens": in_tokens,
        "output_tokens": out_tokens,
        "cost_usd": round(total_cost, 6),
        "price_as_of": prices.as_of,
        "latency_ms_p50": round(statistics.median(latencies)) if latencies else 0,
        "latency_ms_p95": percentile(latencies, 0.95),
        "step_seconds": round(seconds, 2),
        "human_review": len(queue),
        "review_share": round(len(queue) / len(rows), 4) if rows else 0.0,
    }
    ai = run / "ai"
    write_json(ai / "suggestions.json", {"suggestions": suggestions})
    write_json(ai / "ai_report.json", report)
    write_json(ai / "operator_rows.json", {"rows": view})
    with open(ai / "review_queue.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=REVIEW_COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(queue)
    return report


def settings_for_ai(base: Settings, max_calls: int | None) -> Settings:
    """Live-mode settings with a key that is never used by the simulated caller."""
    cap = base.max_calls_per_run if max_calls is None else max_calls
    return replace(base, ai_mode="live", api_key=base.api_key or "simulated", max_calls_per_run=cap)


def main() -> int:
    from meridian_workbench.batch_model import make_caller

    parser = argparse.ArgumentParser(description="Ask the model about the cleared candidates.")
    parser.add_argument("--run", type=Path, required=True, help="the batch's current/ folder")
    parser.add_argument("--max-calls", type=int, default=None)
    parser.add_argument("--drift", action="store_true", help="simulate a model that changed")
    args = parser.parse_args()
    settings = settings_for_ai(load_settings(), args.max_calls)
    print("SIMULATED model: no network, no key, no real cost. Latency and tokens are stand-ins.")
    report = enrich_run(args.run, settings, make_caller(drift=args.drift), simulated=True)
    statuses = ", ".join(f"{k} {v}" for k, v in report["by_status"].items())
    print(f"candidates {report['candidates']}: {statuses}")
    print(f"calls made {report['calls_made']} (cap {report['cap']}), "
          f"reused from cache {report['reused_from_cache']}")  # fmt: skip
    print(f"human review: {report['human_review']} ({report['review_share']:.0%})")
    print(f"tokens in {report['input_tokens']}, out {report['output_tokens']}, "
          f"cost ${report['cost_usd']:.4f} (prices as of {report['price_as_of']})")  # fmt: skip
    print(f"latency p50 {report['latency_ms_p50']} ms, p95 {report['latency_ms_p95']} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
