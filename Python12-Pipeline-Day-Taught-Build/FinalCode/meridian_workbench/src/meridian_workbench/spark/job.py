"""The pipeline job: python -m meridian_workbench.spark.job

One class, six stages, in this order: read, validate, transform, join, quality_check, write.
Each stage takes what the one before it returned and returns something new, so any stage can be
tested alone and a failed run says which stage it stopped in. The job reads its settings from a
PipelineConfig and nothing else. It calls no model, and no model code may be reachable from it.
"""

import argparse
import shutil
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

from meridian_workbench.config import load_settings
from meridian_workbench.errors import QualityGateFailed
from meridian_workbench.spark.candidates import with_attention
from meridian_workbench.spark.job_config import (
    HISTORY_NAME,
    PipelineConfig,
    load_config,
    record_attempt,
    rules_version,
)
from meridian_workbench.spark.joins import (
    CLEARED,
    aggregate_notes,
    join_facts,
    shipment_facts,
    with_clearance,
)
from meridian_workbench.spark.judge import judge_cases, judge_notes, judge_shipments
from meridian_workbench.spark.outputs import (
    replace_current,
    table_facts,
    write_json,
    write_parquet,
)
from meridian_workbench.spark.quality import (
    checks_as_dicts,
    evaluate_checks,
    outcome_of,
)
from meridian_workbench.spark.readers import (
    read_cases_csv,
    read_cases_history,
    read_notes_json,
    read_shipments_csv,
)
from meridian_workbench.spark.session import build_session

CANDIDATE_COLUMNS = [
    "case_id", "order_id", "source", "row_number", "note_id", "note_position", "note_text",
    "note_words", "note_count", "days_overdue", "shipment_status", "scan_age_days",
    "shipment_state",
]  # fmt: skip


@dataclass
class Validated:
    """Per source: the raw read, the rows that passed, the rows that did not."""

    raw: dict[str, DataFrame]
    curated: dict[str, DataFrame]
    rejected: list[DataFrame]
    sources: list[dict[str, Any]]  # file name, input, accepted, quarantined


@dataclass
class Transformed:
    cases: DataFrame  # one row per case_id, with attention
    notes: DataFrame  # one row per case_id
    shipments: DataFrame  # one row per order_id
    orphan_notes: int


@dataclass
class Joined:
    table: DataFrame
    rows_before: int
    rows_after_notes: int
    rows_after: int


@dataclass(frozen=True)
class RunResult:
    outcome: str
    report: dict[str, Any]
    folder: Path


class CasePipelineJob:
    def __init__(self, spark: SparkSession, config: PipelineConfig) -> None:
        self.spark = spark
        self.config = config
        self.rules = rules_version(config)

    # ---- 1. read: declared inputs only, as strings, with row numbers ----
    def read(self) -> dict[str, DataFrame]:
        cfg = self.config
        missing = [f for f in cfg.required_files if not (cfg.data_dir / f).is_file()]
        if missing:
            raise QualityGateFailed(f"required source missing: {', '.join(missing)}")
        raw = {
            "cases": read_cases_csv(self.spark, cfg.data_dir / "cases.csv").cache(),
            "notes": read_notes_json(self.spark, cfg.data_dir / "notes.json").cache(),
            "shipments": read_shipments_csv(self.spark, cfg.data_dir / "shipments.csv").cache(),
        }
        if cfg.history is not None:
            raw["history"] = read_cases_history(self.spark, cfg.history).cache()
        return raw

    # ---- 2. validate: the Class 11 judge, plus one rule across sources ----
    def validate(self, raw: dict[str, DataFrame]) -> Validated:
        cases, cases_bad = judge_cases(raw["cases"], "cases.csv")
        notes, notes_bad = judge_notes(raw["notes"], "notes.json")
        ships, ships_bad = judge_shipments(raw["shipments"], "shipments.csv")
        curated = {"cases": cases, "notes": notes, "shipments": ships}
        rejected = [cases_bad, notes_bad, ships_bad]
        if "history" in raw:
            hist, hist_bad = judge_cases(raw["history"], HISTORY_NAME)
            # One row per case_id across sources: a case in both files is kept from cases.csv.
            clash = hist.join(cases.select("case_id").distinct(), "case_id", "left_semi")
            hist = hist.join(cases.select("case_id").distinct(), "case_id", "left_anti")
            clash_rows = clash.select(
                F.lit(HISTORY_NAME).alias("source"),
                "row_number",
                F.lit("DUPLICATE").alias("category"),
                F.concat(F.lit("case_id "), F.col("case_id"),
                         F.lit(" is also in cases.csv; cases.csv wins")).alias("reason"),
            )  # fmt: skip
            curated["history"] = hist
            rejected += [hist_bad, clash_rows]
        by_source = [
            ("cases.csv", "cases", "cases.csv"),
            ("notes.json", "notes", "notes.json"),
            ("shipments.csv", "shipments", "shipments.csv"),
        ]
        if "history" in raw:
            by_source.insert(1, (HISTORY_NAME, "history", HISTORY_NAME))
        sources = []
        all_rejected = rejected[0]
        for r in rejected[1:]:
            all_rejected = all_rejected.unionByName(r)
        all_rejected = all_rejected.cache()
        for file_name, key, _ in by_source:
            sources.append(
                {
                    "source": file_name,
                    "input": raw[key].count(),
                    "accepted": curated[key].count(),
                    "quarantined": all_rejected.filter(F.col("source") == file_name).count(),
                }
            )
        return Validated(raw, curated, [all_rejected], sources)

    # ---- 3. transform: attention for cases, one row per key for notes and shipments ----
    def transform(self, v: Validated) -> Transformed:
        cfg = self.config
        cases = v.curated["cases"]
        if "history" in v.curated:
            cases = cases.unionByName(v.curated["history"])
        cases = with_attention(cases, cfg.as_of).cache()
        notes = aggregate_notes(v.curated["notes"]).cache()
        ships = shipment_facts(
            v.curated["shipments"], cfg.as_of, cfg.thresholds.max_scan_age_days
        ).cache()
        orphans = v.curated["notes"].join(cases.select("case_id"), "case_id", "left_anti").count()
        return Transformed(cases, notes, ships, orphans)

    # ---- 4. join: left joins on one-row-per-key sides, and a count after each ----
    def join(self, t: Transformed) -> Joined:
        cfg = self.config
        before = t.cases.count()
        after_notes = t.cases.join(t.notes, "case_id", "left").count()
        table = join_facts(t.cases, t.notes, t.shipments)
        table = with_clearance(
            table,
            min_words=cfg.min_note_words,
            hold_states=cfg.thresholds.hold_shipment_states,
        ).cache()
        return Joined(table, before, after_notes, table.count())

    # ---- 5. quality_check: measure with Spark, decide with plain functions ----
    def quality_check(self, v: Validated, t: Transformed, j: Joined) -> dict[str, Any]:
        cfg = self.config
        flagged = j.table.filter(F.col("needs_attention") & (F.col("clearance") != "HISTORICAL"))
        agg = flagged.agg(
            F.count("*").alias("n"),
            F.sum(F.col("has_shipment").cast("int")).alias("with_ship"),
            F.sum((F.col("shipment_state") == "STALE").cast("int")).alias("stale"),
        ).first()
        assert agg is not None
        measured: dict[str, Any] = {
            "missing_sources": [],
            "sources": v.sources,
            "case_rows": j.rows_before,
            "case_distinct": t.cases.select("case_id").distinct().count(),
            "rows_before_join": j.rows_before,
            "rows_after_notes": j.rows_after_notes,
            "rows_after_join": j.rows_after,
            "flagged": int(agg["n"]),
            "flagged_with_shipment": int(agg["with_ship"] or 0),
            "flagged_stale": int(agg["stale"] or 0),
            "orphan_notes": t.orphan_notes,
        }
        checks = evaluate_checks(measured, cfg.thresholds)
        by_state = {
            r["clearance"]: int(r["n"])
            for r in j.table.groupBy("clearance").agg(F.count("*").alias("n")).collect()
        }
        cleared = by_state.get(CLEARED, 0)
        written = min(cleared, cfg.max_candidates)
        return {
            "batch_id": cfg.batch_id,
            "attempt_id": cfg.attempt_id,
            "as_of": cfg.as_of.isoformat(),
            "rules_version": self.rules,
            "outcome": outcome_of(checks),
            "sources": v.sources,
            "funnel": {
                "cases": j.rows_before,
                "flagged": measured["flagged"],
                "historical_not_scoped": by_state.get("HISTORICAL", 0),
                "no_note": by_state.get("NO_NOTE", 0),
                "short_note": by_state.get("SHORT_NOTE", 0),
                "held_stale_shipment": by_state.get("HELD_STALE_SHIPMENT", 0),
                "cleared": cleared,
                "cap": cfg.max_candidates,
                "written": written,
                "left_out_by_cap": cleared - written,
            },
            "checks": checks_as_dicts(checks),
            "model_calls_made": 0,
        }

    # ---- 6. write: stage, read back, then swap in ----
    def write(self, v: Validated, j: Joined, report: dict[str, Any]) -> Path:
        cfg = self.config
        halted = report["outcome"] == "HALTED"
        folder = cfg.batch_dir / ("halted" if halted else f".staging-{cfg.attempt_id}")
        if folder.exists():
            shutil.rmtree(folder)
        write_parquet(v.rejected[0].select("source", "row_number", "category", "reason")
                      .withColumn("batch_id", F.lit(cfg.batch_id)), folder / "quarantine",
                      ["source", "row_number", "category"])  # fmt: skip
        if halted:
            write_json(folder / "quality_report.json", report)  # evidence; no manifest, no tables
            return folder
        write_parquet(j.table.drop("note_text").select(
            "source", "row_number", "case_id", "order_id", "order_status", "promised_date",
            "attention_reason", "needs_attention", "days_overdue", "note_id", "note_count",
            "note_words", "has_note", "shipment_status", "scan_age_days", "shipment_state",
            "has_shipment", "clearance"), folder / "curated" / "cases", ["case_id"])  # fmt: skip
        write_parquet(v.curated["notes"], folder / "curated" / "notes", ["source", "position"])
        write_parquet(v.curated["shipments"], folder / "curated" / "shipments", ["order_id"])
        candidates = (
            j.table.filter(F.col("clearance") == CLEARED)
            .orderBy(F.col("days_overdue").desc(), F.col("case_id").asc())
            .limit(cfg.max_candidates)
            .select(*CANDIDATE_COLUMNS)
        )
        write_parquet(
            candidates,
            folder / "review_candidates",
            [F.col("days_overdue").desc(), F.col("case_id").asc()],  # the order the cap used
        )
        write_json(folder / "quality_report.json", report)
        manifest = {
            "batch_id": cfg.batch_id,
            "attempt_id": cfg.attempt_id,
            "as_of": cfg.as_of.isoformat(),
            "rules_version": self.rules,
            "spark_version": self.spark.version,
            "tables": table_facts(folder),
            "model_calls_made": 0,
        }
        write_json(folder / "manifest.json", manifest)  # last: no manifest means unfinished
        replace_current(folder, cfg.current)
        return cfg.current

    def run(self) -> RunResult:
        cfg = self.config
        record_attempt(cfg.batch_dir, cfg.attempt_id, "started")
        try:
            raw = self.read()
            v = self.validate(raw)
            t = self.transform(v)
            j = self.join(t)
            report = self.quality_check(v, t, j)
            folder = self.write(v, j, report)
        except QualityGateFailed:
            record_attempt(cfg.batch_dir, cfg.attempt_id, "finished", "HALTED")
            raise
        record_attempt(cfg.batch_dir, cfg.attempt_id, "finished", report["outcome"])
        return RunResult(report["outcome"], report, folder)


def print_report(result: RunResult) -> None:
    r = result.report
    print(f"batch {r['batch_id']}, attempt {r['attempt_id']}, rules {r['rules_version']}")
    for s in r["sources"]:
        ok = s["accepted"] + s["quarantined"] == s["input"]
        print(f"{s['source']}: input {s['input']}, accepted {s['accepted']}, "
              f"quarantined {s['quarantined']}, reconciled {'yes' if ok else 'NO'}")  # fmt: skip
    for c in r["checks"]:
        if c["status"] in ("WARN", "FAIL"):
            print(f"{c['status']} {c['name']}: {c['observed']} (needs {c['threshold']})")
    f = r["funnel"]
    print(
        f"{f['flagged']} flagged: {f['cleared']} cleared, {f['no_note']} without a note, "
        f"{f['short_note']} too short, {f['held_stale_shipment']} held for a stale shipment"
    )
    print(
        f"review_candidates: {f['written']} written (cap {f['cap']}), "
        f"{f['left_out_by_cap']} left out by the cap, model calls made: {r['model_calls_made']}"
    )
    print(f"outcome: {r['outcome']}  ->  {result.folder}")


def main() -> int:
    settings = load_settings()
    parser = argparse.ArgumentParser(description="Run the Class 12 pipeline job.")
    parser.add_argument("--data", type=Path, default=None)
    parser.add_argument("--history", type=Path, default=None)
    parser.add_argument("--no-history", action="store_true")
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--as-of", type=date.fromisoformat, default=settings.batch_date)
    parser.add_argument("--max-quarantine-share", type=float, default=None)
    parser.add_argument("--max-candidates", type=int, default=None)
    args = parser.parse_args()
    history: Path | None | str = "default"
    if args.no_history:
        history = None
    elif args.history is not None:
        history = args.history
    config = load_config(
        as_of=args.as_of, data_dir=args.data, history=history, out_root=args.out,
        max_quarantine_share=args.max_quarantine_share, max_candidates=args.max_candidates,
    )  # fmt: skip
    spark = build_session("meridian-pipeline")
    try:
        result = CasePipelineJob(spark, config).run()
    except QualityGateFailed as halt:
        print(f"HALTED: {halt}")
        spark.stop()
        return 2
    print_report(result)
    spark.stop()
    return 2 if result.outcome == "HALTED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
