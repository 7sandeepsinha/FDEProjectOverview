"""Run the attention report: intake gates, batch identity, rules, suggestions, rerun."""

import json
import sys
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from meridian_workbench.ai_client import CallBudget, Caller, SuggestionCache, get_suggestion
from meridian_workbench.async_ai import AsyncCaller, SuggestRequest, suggest_batch
from meridian_workbench.batch import batch_id_from_parts, new_attempt_id
from meridian_workbench.config import Settings, load_settings
from meridian_workbench.context import iter_contexts
from meridian_workbench.cost import build_cost_report, load_prices
from meridian_workbench.domain import (
    CaseContext,
    CaseSuggestion,
    InventoryInfo,
    Ledger,
    RejectedRecord,
    ShipmentInfo,
    SourceEvidence,
    SuggestionStatus,
    SupportCase,
)
from meridian_workbench.errors import IntakeError, ReconciliationError
from meridian_workbench.file_adapters import FolderStore, folder_sources
from meridian_workbench.judge import iter_cases
from meridian_workbench.llm_client import as_caller, call_model
from meridian_workbench.logs import RunLogger, timed
from meridian_workbench.ports import BatchStore, RecordSource, SourceSet
from meridian_workbench.providers import build_client
from meridian_workbench.reconcile import (
    check_quality,
    iter_unique_cases,
    reconcile,
    require_source_set,
)
from meridian_workbench.report import COUNT_ORDER, build_run_report
from meridian_workbench.results import build_result, suggestion_to_dict
from meridian_workbench.sources import pull_sources
from meridian_workbench.streams import batched


@dataclass(frozen=True)
class Intake:
    """What the first pass found. The cases are NOT held here: read them again with iter_cases()."""

    cases: RecordSource
    duplicate_policy: str
    notes: list[SourceEvidence]
    shipments: dict[str, ShipmentInfo]
    inventory: dict[str, InventoryInfo]
    ledgers: list[Ledger]
    rejected: list[RejectedRecord]

    def iter_cases(self) -> Iterator[SupportCase]:
        """A second pass over cases.csv. The first pass already judged every row, so the ledger
        used here is a scratch one."""
        scratch = Ledger(self.cases.name)
        rows = iter_cases(self.cases, scratch)
        for _, case in iter_unique_cases(rows, scratch, self.duplicate_policy):
            yield case


def run_intake(
    sources: SourceSet,
    settings: Settings,
    store: BatchStore,
    logger: RunLogger | None = None,
    pull_delays: Mapping[str, float] | None = None,
) -> Intake:
    """Steps in order: sources, rows, duplicates, quarantine, gate, books.

    Pass one reads every case once, only to count, quarantine and check the gates. No case is
    kept, and no model is called. That is what lets the gate halt a run before any spend.
    The three lookup sources are pulled at the same time when settings.source_workers is above 1.
    """
    require_source_set(sources)
    cases_ledger = Ledger(sources.cases.name)
    pulled = pull_sources(
        sources,
        workers=settings.source_workers,
        timeout=settings.pull_timeout_seconds,
        delays=pull_delays,
        logger=logger,
    )
    notes, notes_ledger = pulled["notes"]
    shipments, shipments_ledger = pulled["shipments"]
    inventory, inventory_ledger = pulled["inventory"]
    rows = iter_cases(sources.cases, cases_ledger)
    for _ in iter_unique_cases(rows, cases_ledger, settings.duplicate_policy):
        pass  # counted and judged; the case itself is let go

    ledgers = [cases_ledger, notes_ledger, shipments_ledger, inventory_ledger]
    rejected = [record for ledger in ledgers for record in ledger.rejected]
    store.write_quarantine(rejected)  # written before any gate can halt the run
    for ledger in ledgers:
        check_quality(ledger, settings.max_quarantine_share)
        reconcile(ledger)
        if logger:
            logger.log(
                "intake",
                source=ledger.source,
                status="RECONCILED",
                counts={
                    "input": ledger.input_rows,
                    "accepted": ledger.accepted,
                    "quarantined": len(ledger.rejected),
                },
            )
    return Intake(
        cases=sources.cases,
        duplicate_policy=settings.duplicate_policy,
        notes=notes,
        shipments=shipments,
        inventory=inventory,
        ledgers=ledgers,
        rejected=rejected,
    )


def _log_suggestion(
    logger: RunLogger | None,
    note: SourceEvidence,
    suggestion: CaseSuggestion,
    latency_ms: int | None,
) -> None:
    if not logger:
        return
    meta = suggestion.meta
    logger.log(
        "suggestion",
        source=note.note_id,
        status=str(suggestion.status),
        latency_ms=latency_ms,
        usage={"input": meta.input_tokens, "output": meta.output_tokens} if meta else None,
        # an abstain reason is written by the model and can paraphrase the note
        detail=None
        if suggestion.status is SuggestionStatus.ABSTAINED
        else suggestion.reason or (meta.detail if meta else None),
    )


def _latest_note(context: CaseContext) -> SourceEvidence | None:
    return context.notes[-1] if context.notes else None  # the latest note wins


def _results_one_by_one(
    batch: Sequence[CaseContext],
    settings: Settings,
    caller: Caller,
    logger: RunLogger | None,
    cache: SuggestionCache | None,
    budget: CallBudget | None,
) -> Iterator[dict[str, Any]]:
    """The Class 8 path: one case at a time, each model call finished before the next begins."""
    for context in batch:
        note = _latest_note(context)
        result = build_result(context.case, note, settings.batch_date)
        if result["needs_interpretation"] and note is not None:
            with timed() as timing:
                suggestion = get_suggestion(
                    context.case.case_id,
                    note,
                    settings,
                    caller=caller,
                    logger=logger,
                    cache=cache,
                    budget=budget,
                )
            result["suggestion"] = suggestion_to_dict(suggestion)
            _log_suggestion(logger, note, suggestion, timing.get("latency_ms"))
        yield result


def _results_together(
    batch: Sequence[CaseContext],
    settings: Settings,
    caller: Caller,
    acaller: AsyncCaller | None,
    logger: RunLogger | None,
    cache: SuggestionCache,
    budget: CallBudget,
) -> Iterator[dict[str, Any]]:
    """The Class 9 path: the model questions of one batch are asked together, under a bound.

    Results are still yielded in the order of the cases. Each answer is matched to its result by
    case_id before it is attached, so a mix-up stops the run instead of reaching the report.
    """
    built: list[tuple[dict[str, Any], SourceEvidence | None]] = []
    requests: list[SuggestRequest] = []
    for context in batch:
        note = _latest_note(context)
        result = build_result(context.case, note, settings.batch_date)
        built.append((result, note))
        if result["needs_interpretation"] and note is not None:
            requests.append(SuggestRequest(context.case.case_id, note))
    answers = iter(
        suggest_batch(
            requests,
            settings,
            caller=caller,
            acaller=acaller,
            cache=cache,
            budget=budget,
            logger=logger,
        )
    )
    for result, note in built:
        if result["needs_interpretation"] and note is not None:
            answer = next(answers)
            if answer.suggestion.case_id != result["case_id"]:
                raise ReconciliationError(
                    f"a suggestion for {answer.suggestion.case_id} reached {result['case_id']}"
                )
            result["suggestion"] = suggestion_to_dict(answer.suggestion)
            _log_suggestion(logger, note, answer.suggestion, answer.latency_ms)
        yield result


def iter_results(
    intake: Intake,
    settings: Settings,
    caller: Caller,
    logger: RunLogger | None = None,
    budget: CallBudget | None = None,
    acaller: AsyncCaller | None = None,
) -> Iterator[dict[str, Any]]:
    """Yield one result per case, as it is made. Nothing is kept after it is yielded.

    The suggestion cache is read once, and saved after every batch of cases and again if the
    run stops early, so answers already paid for are never lost. In live mode with
    max_concurrency above 1, the model questions of each batch are asked together (Class 9).
    """
    cache = None if settings.ai_mode == "recorded" else SuggestionCache(settings.cache_path)
    together = cache is not None and settings.max_concurrency > 1
    shared_budget = budget if budget is not None else CallBudget(0)
    contexts = iter_contexts(intake.iter_cases(), intake.notes, intake.shipments, intake.inventory)
    try:
        for batch in batched(contexts, settings.batch_size):
            if together and cache is not None:
                yield from _results_together(
                    batch, settings, caller, acaller, logger, cache, shared_budget
                )
            else:
                yield from _results_one_by_one(batch, settings, caller, logger, cache, budget)
            if cache:
                cache.flush()
    finally:
        if cache:
            cache.flush()


def process_cases(
    intake: Intake, settings: Settings, caller: Caller, logger: RunLogger | None = None
) -> list[dict[str, Any]]:
    """All results in a list. Fine for a small batch; run_batch streams instead."""
    return list(iter_results(intake, settings, caller, logger))


def build_summary(
    batch_id: str,
    attempt_id: str,
    settings: Settings,
    intake: Intake,
    flagged_results: list[dict[str, Any]],
    cases_total: int,
) -> dict[str, Any]:
    flagged = []
    for r in flagged_results:
        s = r["suggestion"]
        flagged.append(
            {
                "case_id": r["case_id"],
                "reason": r["reason"],
                "days_overdue": r["days_overdue"],
                "suggestion": None
                if s is None
                else {
                    "status": s["status"],
                    "mode": s["meta"]["mode"],
                    "issue_family": s["issue_family"],
                    "review_required": s["review_required"],
                    "reason": s["reason"],
                },
            }
        )
    return {
        "batch_id": batch_id,
        "batch_date": settings.batch_date.isoformat(),
        "attempt_id": attempt_id,
        "duplicate_policy": settings.duplicate_policy,
        "files": [
            {
                "source": ledger.source,
                "input_rows": ledger.input_rows,
                "accepted": ledger.accepted,
                "quarantined": len(ledger.rejected),
            }
            for ledger in intake.ledgers
        ],
        "cases_total": cases_total,
        "flagged": flagged,
        "rejected": [
            {
                "source": record.source,
                "row_number": record.row_number,
                "category": str(record.category),
                "reason": record.reason,
            }
            for record in intake.rejected
        ],
    }


def run_batch_with(
    sources: SourceSet,
    store_for: Callable[[str], BatchStore],
    settings: Settings,
    caller: Caller,
    acaller: AsyncCaller | None = None,
    pull_delays: Mapping[str, float] | None = None,
) -> dict[str, Any]:
    """Run one batch on any sources and any store, or return the finished result of an earlier
    attempt at the same batch.

    The core of the application. It is given its sources, a way to open the store for a batch ID,
    and a model caller; it knows no folder, no file name and no vendor. `acaller` and
    `pull_delays` are for bench.py and the tests: an awaitable model, and SIMULATED waits for the
    three lookup sources. The pipeline itself never invents either.
    """
    require_source_set(sources)
    rules: dict[str, Any] = {
        "ai_mode": settings.ai_mode,
        "model": settings.model,
        "prompt_version": settings.prompt_version,
        "duplicate_policy": settings.duplicate_policy,
        "max_quarantine_share": settings.max_quarantine_share,
    }
    if settings.ai_mode == "live":  # these change live answers only, so recorded batch IDs stay put
        rules["provider"] = settings.provider
        rules["max_tokens"] = settings.max_tokens
        rules["max_calls_per_run"] = settings.max_calls_per_run
        rules["min_note_words"] = settings.min_note_words
    parts = [(source.name, source.identity()) for source in sources.all()]
    batch_id = batch_id_from_parts(parts, settings.batch_date, json.dumps(rules, sort_keys=True))
    store = store_for(batch_id)
    attempt = new_attempt_id()
    logger = store.open_logger(batch_id, attempt)

    finished = store.read_document("summary.json")
    if finished is not None:  # the marker is written last, so its presence means it finished
        store.log_attempt(attempt, "reused finished batch; no work repeated")
        logger.log("rerun", status="REUSED", detail="finished batch found; no work repeated")
        summary: dict[str, Any] = finished
        return summary

    budget = CallBudget(settings.max_calls_per_run)
    flagged_results: list[dict[str, Any]] = []
    try:
        intake = run_intake(sources, settings, store, logger, pull_delays)

        def stream() -> Iterator[dict[str, Any]]:
            """Pass each result to the writer, keep only the flagged ones, then check the books."""
            count = 0
            for result in iter_results(intake, settings, caller, logger, budget, acaller):
                count += 1
                if result["needs_attention"]:
                    flagged_results.append(result)
                yield result
            if count != intake.ledgers[0].accepted:
                raise ReconciliationError(
                    f"{count} results for {intake.ledgers[0].accepted} accepted cases"
                )

        cases_total = store.write_results(stream())
    except IntakeError as problem:
        store.log_attempt(attempt, f"halted: {problem}")
        logger.log("halt", status="HALTED", detail=str(problem))
        raise

    summary = build_summary(batch_id, attempt, settings, intake, flagged_results, cases_total)
    newest_scan = max((s.last_scan_date for s in intake.shipments.values()), default=None)
    report = build_run_report(summary, flagged_results, settings, newest_scan)
    store.write_document("run_report.json", report)
    costs = build_cost_report(
        batch_id,
        settings,
        load_prices(settings.prices_path),
        flagged_results,
        cases_total,
        budget.used,
    )
    store.write_document("cost_report.json", costs)
    logger.log("report", status="COMPLETED", counts=report["counts"])
    store.write_document("summary.json", summary)  # written last: it means "finished"
    store.log_attempt(attempt, "completed")
    return summary


def run_batch(
    data_dir: Path,
    settings: Settings,
    caller: Caller = call_model,
    acaller: AsyncCaller | None = None,
    pull_delays: Mapping[str, float] | None = None,
) -> dict[str, Any]:
    """Run one batch on a data folder, writing to outputs/batches/<batch id>/.

    This is the composition root: the one place that picks the file adapters and the default
    model caller, and hands them to run_batch_with.
    """

    def store_for(batch_id: str) -> BatchStore:
        return FolderStore(settings.output_dir / "batches" / batch_id)

    sources = folder_sources(data_dir)
    return run_batch_with(sources, store_for, settings, caller, acaller, pull_delays)


def main() -> int:
    settings = load_settings()
    caller = as_caller(build_client(settings)) if settings.ai_mode == "live" else call_model
    try:
        summary = run_batch(settings.data_dir, settings, caller)
    except IntakeError as problem:
        print(f"HALTED: {problem}", file=sys.stderr)
        return 2

    for record in summary["rejected"]:
        print(
            f"REJECTED {record['source']} row {record['row_number']} "
            f"({record['category']}): {record['reason']}"
        )
    for ledger in summary["files"]:
        balanced = ledger["accepted"] + ledger["quarantined"] == ledger["input_rows"]
        print(
            f"{ledger['source']}: input {ledger['input_rows']}, accepted {ledger['accepted']}, "
            f"quarantined {ledger['quarantined']}, reconciled {'yes' if balanced else 'NO'}"
        )
    for item in summary["flagged"]:
        print(f"{item['case_id']}: {item['reason']} ({item['days_overdue']} days)")
        s = item["suggestion"]
        if s is None:
            continue
        if s["status"] == "OK":
            print(
                f"    suggestion ({s['mode']}): {s['issue_family']}, "
                f"review_required={s['review_required']}"
            )
        else:
            print(f"    suggestion ({s['mode']}): {s['status']} - {s['reason']}")
    flagged = len(summary["flagged"])
    print(f"{flagged} of {summary['cases_total']} cases need attention")
    report_path = settings.output_dir / "batches" / summary["batch_id"] / "run_report.json"
    if report_path.is_file():
        counts = json.loads(report_path.read_text(encoding="utf-8"))["counts"]
        print("run report: " + ", ".join(f"{name} {counts[name]}" for name in COUNT_ORDER))
    cost_path = report_path.with_name("cost_report.json")
    if settings.ai_mode == "live" and cost_path.is_file():
        c = json.loads(cost_path.read_text(encoding="utf-8"))
        print(
            f"cost report: {c['model_calls']} model calls, {c['cache_hits']} cache hits, "
            f"{c['skipped_short_note']} skipped, {c['skipped_by_cap']} over the cap, "
            f"cost {c['cost']} {c['price_table']['currency']} "
            f"(prices as of {c['price_table']['as_of']}, an assumption)"
        )
    print(f"batch {summary['batch_id']} (attempt {summary['attempt_id']})")
    return 0
