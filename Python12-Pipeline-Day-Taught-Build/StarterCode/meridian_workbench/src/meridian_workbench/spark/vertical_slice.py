"""The vertical slice: python -m meridian_workbench.spark.vertical_slice

One thin run through the whole path, small but complete: read four sources (a CSV, a JSON list,
a second CSV and a historical Parquet file), judge them with the Python contract's own words,
write curated and rejected Parquet, and write the bounded review_candidates table for Class 12.
No model is called. Spark does preparation; the model comes later, outside Spark.
"""

import argparse
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

from meridian_workbench.config import load_settings
from meridian_workbench.cost import load_prices
from meridian_workbench.errors import QualityGateFailed
from meridian_workbench.spark.candidates import all_flagged, review_candidates, with_attention
from meridian_workbench.spark.estimate import estimate_cost, typical_reply_tokens
from meridian_workbench.spark.judge import judge_cases, judge_notes, judge_shipments
from meridian_workbench.spark.readers import (
    read_cases_csv,
    read_cases_history,
    read_notes_json,
    read_shipments_csv,
)
from meridian_workbench.spark.session import build_session

HISTORY_NAME = "cases_2024.parquet"


@dataclass(frozen=True)
class SliceResult:
    counts: list[dict[str, Any]]
    manifest: dict[str, Any]


def write_parquet(df: DataFrame, path: Path) -> None:
    """One part file is plenty for tables this size. Overwrite makes a rerun safe."""
    df.coalesce(1).write.mode("overwrite").parquet(str(path))


def _count_row(
    source: str, read: DataFrame, curated: DataFrame, rejected: DataFrame
) -> dict[str, Any]:
    return {
        "source": source,
        "input": read.count(),
        "accepted": curated.count(),
        "quarantined": rejected.count(),
    }


def quality_gate(counts: list[dict[str, Any]], max_share: float) -> None:
    """The Python gate (reconcile.check_quality), for counts that Spark produced. Same words."""
    for row in counts:
        if row["input"] == 0:
            raise QualityGateFailed(
                f"{row['source']} has no data rows; an empty file is a problem, not a quiet success"
            )
        share = row["quarantined"] / row["input"]
        if share > max_share:
            raise QualityGateFailed(
                f"{row['source']}: {row['quarantined']} of {row['input']} rows ({share:.0%}) were "
                f"quarantined; the limit is {max_share:.0%}"
            )


def run_slice(
    spark: SparkSession,
    data_dir: Path,
    history: Path | None,
    out: Path,
    *,
    as_of: date,
    min_words: int,
    max_candidates: int,
    model: str,
    prompt_version: str,
    max_output_tokens: int,
    max_quarantine_share: float = 0.05,
) -> SliceResult:
    # cache(): each source is numbered once and then reused for the judge and for the counts.
    cases_raw = read_cases_csv(spark, data_dir / "cases.csv").cache()
    notes_raw = read_notes_json(spark, data_dir / "notes.json").cache()
    ships_raw = read_shipments_csv(spark, data_dir / "shipments.csv").cache()
    cases, cases_bad = judge_cases(cases_raw, "cases.csv")
    notes, notes_bad = judge_notes(notes_raw, "notes.json")
    ships, ships_bad = judge_shipments(ships_raw, "shipments.csv")

    inputs = [("cases.csv", cases_raw, cases, cases_bad)]
    curated_cases, rejected = cases, cases_bad
    if history is not None:
        hist_raw = read_cases_history(spark, history).cache()
        hist, hist_bad = judge_cases(hist_raw, HISTORY_NAME)
        inputs.append((HISTORY_NAME, hist_raw, hist, hist_bad))
        curated_cases = curated_cases.unionByName(hist)
        rejected = rejected.unionByName(hist_bad)
    inputs += [
        ("notes.json", notes_raw, notes, notes_bad),
        ("shipments.csv", ships_raw, ships, ships_bad),
    ]
    rejected = rejected.unionByName(notes_bad).unionByName(ships_bad)

    # Cache what is read more than once, so the files are not read again for every write.
    curated_cases = with_attention(curated_cases, as_of).cache()
    rejected = rejected.cache()

    write_parquet(curated_cases, out / "curated" / "cases")
    write_parquet(notes, out / "curated" / "notes")
    write_parquet(ships, out / "curated" / "shipments")
    write_parquet(rejected, out / "rejected")

    counts = [_count_row(name, raw, ok, bad) for name, raw, ok, bad in inputs]
    quality_gate(counts, max_quarantine_share)  # rejected is already on disk, as in Python
    flagged = all_flagged(cases, notes, ships, as_of=as_of, min_words=min_words).cache()
    candidates = review_candidates(flagged, max_candidates).cache()
    write_parquet(candidates, out / "review_candidates")

    by_state = {
        r["eligibility"]: r["n"]
        for r in flagged.groupBy("eligibility").agg(F.count("*").alias("n")).collect()
    }
    totals = candidates.agg(
        F.count("*").alias("n"), F.coalesce(F.sum(F.length("note_text")), F.lit(0)).alias("chars")
    ).first()
    assert totals is not None
    eligible = int(by_state.get("ELIGIBLE", 0))
    prices = load_prices(Path("config/prices.toml"))
    estimate = estimate_cost(
        candidates=int(totals["n"]),
        note_chars=int(totals["chars"]),
        prompt_version=prompt_version,
        model=model,
        prices=prices,
        typical_output_tokens=typical_reply_tokens(Path("fixtures/recorded_responses.json")),
        max_output_tokens=max_output_tokens,
    )
    manifest: dict[str, Any] = {
        "as_of": as_of.isoformat(),
        "spark_version": spark.version,
        "files": counts,
        "flagged": sum(by_state.values()),
        "eligible": eligible,
        "no_note": int(by_state.get("NO_NOTE", 0)),
        "skipped_short": int(by_state.get("SKIPPED_SHORT", 0)),
        "min_note_words": min_words,
        "cap": max_candidates,
        "written": int(totals["n"]),
        "left_out_by_cap": eligible - int(totals["n"]),
        "model_calls_made": 0,
        "estimate": estimate.__dict__,
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")  # last
    return SliceResult(counts, manifest)


def main() -> int:
    settings = load_settings()
    parser = argparse.ArgumentParser(description="Run the Spark vertical slice.")
    parser.add_argument("--data", type=Path, default=settings.data_dir)
    parser.add_argument("--history", type=Path, default=Path("history") / HISTORY_NAME)
    parser.add_argument("--no-history", action="store_true")
    parser.add_argument("--out", type=Path, default=Path("outputs/spark"))
    parser.add_argument("--as-of", type=date.fromisoformat, default=settings.batch_date)
    parser.add_argument("--max-candidates", type=int, default=settings.max_calls_per_run or 200)
    args = parser.parse_args()
    spark = build_session("meridian-slice")
    try:
        result = _run(spark, args, settings)
    except QualityGateFailed as halt:
        print(f"HALTED: {halt}")
        spark.stop()
        return 2
    return _report(spark, result)


def _run(spark: SparkSession, args: argparse.Namespace, settings: Any) -> SliceResult:
    return run_slice(
        spark, args.data, None if args.no_history else args.history, args.out,
        as_of=args.as_of, min_words=settings.min_note_words, max_candidates=args.max_candidates,
        model=settings.model, prompt_version=settings.prompt_version,
        max_output_tokens=settings.max_tokens,
        max_quarantine_share=settings.max_quarantine_share,
    )  # fmt: skip


def _report(spark: SparkSession, result: SliceResult) -> int:
    for row in result.counts:
        ok = row["accepted"] + row["quarantined"] == row["input"]
        print(f"{row['source']}: input {row['input']}, accepted {row['accepted']}, "
              f"quarantined {row['quarantined']}, reconciled {'yes' if ok else 'NO'}")  # fmt: skip
    m = result.manifest
    print(f"{m['flagged']} flagged: {m['eligible']} eligible, {m['skipped_short']} too short, "
          f"{m['no_note']} without a note")  # fmt: skip
    print(f"review_candidates: {m['written']} rows written (cap {m['cap']}), "
          f"model calls made: {m['model_calls_made']}")  # fmt: skip
    jobs = len(spark.sparkContext.statusTracker().getJobIdsForGroup())
    print(f"spark jobs run: {jobs}")
    spark.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
