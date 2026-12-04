"""Run the attention report: intake gates, batch identity, rules, suggestions, rerun."""

import json
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from meridian_workbench.ai_client import CallBudget, Caller, SuggestionCache, get_suggestion
from meridian_workbench.batch import (
    batch_id_for,
    log_attempt,
    new_attempt_id,
    write_json_atomic,
    write_quarantine,
)
from meridian_workbench.config import Settings, load_settings
from meridian_workbench.context import iter_contexts
from meridian_workbench.cost import build_cost_report, load_prices
from meridian_workbench.domain import (
    InventoryInfo,
    Ledger,
    RejectedRecord,
    ShipmentInfo,
    SourceEvidence,
    SuggestionStatus,
    SupportCase,
)
from meridian_workbench.errors import IntakeError, ReconciliationError
from meridian_workbench.fileio import write_json_array
from meridian_workbench.llm_client import call_model
from meridian_workbench.loaders import (
    iter_cases,
    load_inventory,
    load_notes,
    load_shipments,
)
from meridian_workbench.logs import RunLogger, timed
from meridian_workbench.reconcile import (
    REQUIRED_SOURCES,
    check_quality,
    iter_unique_cases,
    reconcile,
    require_sources,
)
from meridian_workbench.report import COUNT_ORDER, build_run_report
from meridian_workbench.results import build_result, suggestion_to_dict
from meridian_workbench.streams import batched


@dataclass(frozen=True)
class Intake:
    """What the first pass found. The cases are NOT held here: read them again with iter_cases()."""

    cases_path: Path
    duplicate_policy: str
    notes: list[SourceEvidence]
    shipments: dict[str, ShipmentInfo]
    inventory: dict[str, InventoryInfo]
    ledgers: list[Ledger]
    rejected: list[RejectedRecord]

    def iter_cases(self) -> Iterator[SupportCase]:
        """A second pass over cases.csv. The first pass already judged every row, so the ledger
        used here is a scratch one."""
        scratch = Ledger(self.cases_path.name)
        rows = iter_cases(self.cases_path, scratch)
        for _, case in iter_unique_cases(rows, scratch, self.duplicate_policy):
            yield case


def run_intake(
    data_dir: Path, settings: Settings, out_dir: Path, logger: RunLogger | None = None
) -> Intake:
    """Steps in order: files, rows, duplicates, quarantine, gate, books.

    Pass one reads every case once, only to count, quarantine and check the gates. No case is
    kept, and no model is called. That is what lets the gate halt a run before any spend.
    """
    require_sources(data_dir)
    cases_ledger = Ledger("cases.csv")
    notes, notes_ledger = load_notes(data_dir / "notes.json")
    shipments, shipments_ledger = load_shipments(data_dir / "shipments.csv")
    inventory, inventory_ledger = load_inventory(data_dir / "inventory.csv")
    rows = iter_cases(data_dir / "cases.csv", cases_ledger)
    for _ in iter_unique_cases(rows, cases_ledger, settings.duplicate_policy):
        pass  # counted and judged; the case itself is let go

    ledgers = [cases_ledger, notes_ledger, shipments_ledger, inventory_ledger]
    rejected = [record for ledger in ledgers for record in ledger.rejected]
    write_quarantine(
        rejected, out_dir / "quarantine.csv"
    )  # written before any gate can halt the run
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
        cases_path=data_dir / "cases.csv",
        duplicate_policy=settings.duplicate_policy,
        notes=notes,
        shipments=shipments,
        inventory=inventory,
        ledgers=ledgers,
        rejected=rejected,
    )


def iter_results(
    intake: Intake,
    settings: Settings,
    caller: Caller,
    logger: RunLogger | None = None,
    budget: CallBudget | None = None,
) -> Iterator[dict[str, Any]]:
    """Yield one result per case, as it is made. Nothing is kept after it is yielded.

    The suggestion cache is read once, and saved after every batch of cases and again if the
    run stops early, so answers already paid for are never lost.
    """
    cache = None if settings.ai_mode == "recorded" else SuggestionCache(settings.cache_path)
    contexts = iter_contexts(intake.iter_cases(), intake.notes, intake.shipments, intake.inventory)
    try:
        for batch in batched(contexts, settings.batch_size):
            for context in batch:
                note = context.notes[-1] if context.notes else None  # the latest note wins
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
                    if logger:
                        meta = suggestion.meta
                        logger.log(
                            "suggestion",
                            source=note.note_id,
                            status=str(suggestion.status),
                            latency_ms=timing.get("latency_ms"),
                            usage={"input": meta.input_tokens, "output": meta.output_tokens}
                            if meta
                            else None,
                            # an abstain reason is written by the model and can paraphrase the note
                            detail=None
                            if suggestion.status is SuggestionStatus.ABSTAINED
                            else suggestion.reason or (meta.detail if meta else None),
                        )
                yield result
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


def run_batch(data_dir: Path, settings: Settings, caller: Caller = call_model) -> dict[str, Any]:
    """Run one batch, or return the finished result of an earlier attempt at the same batch."""
    require_sources(data_dir)
    files = [data_dir / name for name in REQUIRED_SOURCES]
    rules: dict[str, Any] = {
        "ai_mode": settings.ai_mode,
        "model": settings.model,
        "prompt_version": settings.prompt_version,
        "duplicate_policy": settings.duplicate_policy,
        "max_quarantine_share": settings.max_quarantine_share,
    }
    if settings.ai_mode == "live":  # these change live answers only, so recorded batch IDs stay put
        rules["max_tokens"] = settings.max_tokens
        rules["max_calls_per_run"] = settings.max_calls_per_run
        rules["min_note_words"] = settings.min_note_words
    batch_id = batch_id_for(files, settings.batch_date, json.dumps(rules, sort_keys=True))
    out_dir = settings.output_dir / "batches" / batch_id
    attempt = new_attempt_id()
    summary_path = out_dir / "summary.json"
    logger = RunLogger(out_dir / "run.log.jsonl", batch_id, attempt)

    if (
        summary_path.is_file()
    ):  # the marker is written last, so its presence means the batch finished
        log_attempt(out_dir, attempt, "reused finished batch; no work repeated")
        logger.log("rerun", status="REUSED", detail="finished batch found; no work repeated")
        return json.loads(summary_path.read_text(encoding="utf-8"))

    out_dir.mkdir(parents=True, exist_ok=True)
    budget = CallBudget(settings.max_calls_per_run)
    flagged_results: list[dict[str, Any]] = []
    try:
        intake = run_intake(data_dir, settings, out_dir, logger)

        def stream() -> Iterator[dict[str, Any]]:
            """Pass each result to the writer, keep only the flagged ones, then check the books."""
            count = 0
            for result in iter_results(intake, settings, caller, logger, budget):
                count += 1
                if result["needs_attention"]:
                    flagged_results.append(result)
                yield result
            if count != intake.ledgers[0].accepted:
                raise ReconciliationError(
                    f"{count} results for {intake.ledgers[0].accepted} accepted cases"
                )

        cases_total = write_json_array(out_dir / "attention_report.json", stream())
    except IntakeError as problem:
        log_attempt(out_dir, attempt, f"halted: {problem}")
        logger.log("halt", status="HALTED", detail=str(problem))
        raise

    summary = build_summary(batch_id, attempt, settings, intake, flagged_results, cases_total)
    newest_scan = max((s.last_scan_date for s in intake.shipments.values()), default=None)
    report = build_run_report(summary, flagged_results, settings, newest_scan)
    write_json_atomic(out_dir / "run_report.json", report)
    costs = build_cost_report(
        batch_id,
        settings,
        load_prices(settings.prices_path),
        flagged_results,
        cases_total,
        budget.used,
    )
    write_json_atomic(out_dir / "cost_report.json", costs)
    logger.log("report", status="COMPLETED", counts=report["counts"])
    write_json_atomic(summary_path, summary)  # written last: it means "finished"
    log_attempt(out_dir, attempt, "completed")
    return summary


def main() -> int:
    settings = load_settings()
    try:
        summary = run_batch(settings.data_dir, settings)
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
