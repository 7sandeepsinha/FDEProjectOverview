"""Pipeline Day: the stages, the quality rules, the safe write and the rerun.

The decisions are plain functions and are tested without Spark. The stages, the joins and a whole
run on the Class 12 batch use the shared session (conftest.py: spark).
"""

import json
import shutil
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from pyspark.sql import SparkSession
from pyspark.sql import functions as F

from meridian_workbench.errors import QualityGateFailed
from meridian_workbench.run_files import (
    content_hash,
    read_rows,
    table_facts,
    verify_run,
)
from meridian_workbench.spark.job import CasePipelineJob, RunResult
from meridian_workbench.spark.job_config import (
    SOURCES,
    Thresholds,
    batch_id_for,
    load_config,
    next_attempt_id,
    record_attempt,
    rules_version,
)
from meridian_workbench.spark.joins import (
    aggregate_notes,
    join_facts,
    shipment_facts,
    with_clearance,
)
from meridian_workbench.spark.quality import blocking, evaluate_checks, outcome_of
from meridian_workbench.spark.rerun_check import compare, snapshot

ROOT = Path(__file__).resolve().parents[1]
BATCH = ROOT / "fixtures" / "batch_b12"
AS_OF = date(2025, 3, 10)
T = Thresholds(0.05, 1.0, 0.80, 0.30, ("STALE",), 14)


def measured(**changes: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "missing_sources": [],
        "sources": [{"source": "cases.csv", "input": 100, "accepted": 97, "quarantined": 3}],
        "case_rows": 97, "case_distinct": 97, "rows_before_join": 97, "rows_after_notes": 97,
        "rows_after_join": 97, "flagged": 50, "flagged_with_shipment": 45, "flagged_stale": 5,
        "orphan_notes": 0,
    }  # fmt: skip
    return {**base, **changes}


# ---- declared inputs, ids, fingerprints (no Spark) ----


@pytest.mark.unit
def test_every_source_declares_its_grain_and_keys() -> None:
    assert [s.name for s in SOURCES] == ["cases", "notes", "shipments", "history"]
    assert all(s.grain and s.keys for s in SOURCES)
    assert [s.name for s in SOURCES if s.required] == ["cases", "notes", "shipments"]


@pytest.mark.unit
def test_batch_id_is_its_inputs(tmp_path: Path) -> None:
    for name in ("cases.csv", "notes.json", "shipments.csv"):
        shutil.copy(BATCH / name, tmp_path / name)
    files = [("cases", tmp_path / "cases.csv"), ("notes", tmp_path / "notes.json")]
    first = batch_id_for(AS_OF, files)
    assert first == batch_id_for(AS_OF, files)
    assert first != batch_id_for(date(2025, 3, 11), files)
    with open(tmp_path / "cases.csv", "a", encoding="utf-8") as f:
        f.write("C-9999,O-9999,SHIPPED,2025-03-01\n")
    assert first != batch_id_for(AS_OF, files)


@pytest.mark.unit
def test_attempt_ids_count_up_and_a_crashed_attempt_still_counts(tmp_path: Path) -> None:
    assert next_attempt_id(tmp_path) == "A-001"
    record_attempt(tmp_path, "A-001", "started")  # no 'finished' line: it crashed
    assert next_attempt_id(tmp_path) == "A-002"
    record_attempt(tmp_path, "A-002", "started")
    record_attempt(tmp_path, "A-002", "finished", "PASSED")
    assert next_attempt_id(tmp_path) == "A-003"


@pytest.mark.unit
def test_rules_version_changes_when_a_rule_changes(tmp_path: Path) -> None:
    base = load_config(as_of=AS_OF, data_dir=BATCH, out_root=tmp_path)
    same = load_config(as_of=AS_OF, data_dir=BATCH, out_root=tmp_path)
    capped = load_config(as_of=AS_OF, data_dir=BATCH, out_root=tmp_path, max_candidates=50)
    assert rules_version(base) == rules_version(same)
    assert rules_version(base) != rules_version(capped)
    assert base.batch_id == capped.batch_id  # same data, same batch: only the rules differ


# ---- the quality decisions (no Spark) ----


@pytest.mark.unit
def test_a_clean_run_passes_every_check() -> None:
    checks = evaluate_checks(measured(), T)
    assert outcome_of(checks) == "PASSED"
    assert not blocking(checks)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("changes", "failing"),
    [
        ({"sources": [{"source": "cases.csv", "input": 100, "accepted": 90, "quarantined": 10}]},
         "quarantine share: cases.csv"),
        ({"sources": [{"source": "cases.csv", "input": 100, "accepted": 96, "quarantined": 3}]},
         "reconciled: cases.csv"),
        ({"sources": [{"source": "cases.csv", "input": 0, "accepted": 0, "quarantined": 0}]},
         "quarantine share: cases.csv"),
        ({"case_distinct": 90}, "case grain"),
        ({"rows_after_join": 140}, "join amplification"),
        ({"missing_sources": ["notes.json"]}, "required sources"),
    ],
)  # fmt: skip
def test_a_blocking_check_halts_the_batch(changes: dict[str, Any], failing: str) -> None:
    checks = evaluate_checks(measured(**changes), T)
    assert outcome_of(checks) == "HALTED"
    assert failing in [c.name for c in blocking(checks)]


@pytest.mark.unit
def test_a_warning_does_not_halt() -> None:
    checks = evaluate_checks(measured(flagged_with_shipment=20, flagged_stale=15), T)
    assert outcome_of(checks) == "PASSED_WITH_WARNINGS"
    assert {c.name for c in checks if c.status == "WARN"} == {
        "shipment coverage (flagged cases)",
        "shipment freshness (flagged cases)",
    }


# ---- aggregate before joining (Spark) ----


@pytest.mark.spark
def test_notes_become_one_row_per_case_and_ties_are_broken_by_note_id(spark: SparkSession) -> None:
    notes = spark.createDataFrame(
        [("notes.json", 1, "N-2", "C-1", "old"), ("notes.json", 2, "N-9", "C-1", "tie b"),
         ("notes.json", 2, "N-3", "C-1", "tie a"), ("notes.json", 3, "N-4", "C-2", "only")],
        ["source", "position", "note_id", "case_id", "text"],
    )  # fmt: skip
    rows = {r["case_id"]: r for r in aggregate_notes(notes).collect()}
    assert len(rows) == 2
    assert rows["C-1"]["note_count"] == 3
    assert rows["C-1"]["note_position"] == 2
    assert rows["C-1"]["note_id"] == "N-3"  # same position: the smaller note_id wins
    assert rows["C-2"]["note_count"] == 1


@pytest.mark.spark
def test_joining_raw_notes_multiplies_rows_and_joining_aggregated_notes_does_not(
    spark: SparkSession,
) -> None:
    cases = spark.createDataFrame([("C-1",), ("C-2",), ("C-3",)], ["case_id"])
    notes = spark.createDataFrame(
        [("notes.json", 1, "N-1", "C-1", "a"), ("notes.json", 2, "N-2", "C-1", "b"),
         ("notes.json", 3, "N-3", "C-1", "c"), ("notes.json", 4, "N-4", "C-2", "d")],
        ["source", "position", "note_id", "case_id", "text"],
    )  # fmt: skip
    assert cases.join(notes, "case_id", "left").count() == 5  # 3 cases became 5 rows
    assert cases.join(aggregate_notes(notes), "case_id", "left").count() == 3


@pytest.mark.spark
def test_a_case_without_note_or_shipment_survives_a_left_join_with_flags(
    spark: SparkSession,
) -> None:
    cases = spark.createDataFrame(
        [("cases.csv", 2, "C-1", "O-1", True, 5), ("cases.csv", 3, "C-2", "O-2", True, 2)],
        ["source", "row_number", "case_id", "order_id", "needs_attention", "days_overdue"],
    )
    notes = aggregate_notes(
        spark.createDataFrame(
            [("notes.json", 1, "N-1", "C-1", "Held at depot awaiting address confirmation")],
            ["source", "position", "note_id", "case_id", "text"],
        )
    )
    ships = shipment_facts(
        spark.createDataFrame(
            [("shipments.csv", 2, "O-1", "CARRIER_A", "IN_TRANSIT", date(2025, 2, 1))],
            ["source", "row_number", "order_id", "carrier", "shipment_status", "last_scan_date"],
        ),
        AS_OF,
        14,
    )
    rows = {
        r["case_id"]: r
        for r in with_clearance(
            join_facts(cases, notes, ships), min_words=3, hold_states=("STALE",)
        ).collect()
    }
    assert (
        rows["C-1"]["shipment_state"] == "STALE"
        and rows["C-1"]["clearance"] == "HELD_STALE_SHIPMENT"
    )
    assert rows["C-2"]["has_note"] is False and rows["C-2"]["clearance"] == "NO_NOTE"
    assert rows["C-2"]["shipment_state"] == "MISSING" and rows["C-2"]["has_shipment"] is False


# ---- a whole run on the Class 12 batch ----


def _run(spark: SparkSession, out: Path, **changes: Any) -> tuple[RunResult, Any]:
    config = load_config(as_of=AS_OF, data_dir=BATCH, out_root=out, **changes)
    return CasePipelineJob(spark, config).run(), config


@pytest.fixture(scope="module")
def first_run(
    spark: SparkSession, tmp_path_factory: pytest.TempPathFactory
) -> tuple[RunResult, Any]:
    return _run(spark, tmp_path_factory.mktemp("pipeline"))


@pytest.mark.spark
def test_the_batch_run_passes_and_every_source_reconciles(first_run: tuple[RunResult, Any]) -> None:
    result, _ = first_run
    assert result.outcome == "PASSED"
    counts = {
        s["source"]: (s["input"], s["accepted"], s["quarantined"]) for s in result.report["sources"]
    }
    assert counts == {
        "cases.csv": (402, 390, 12),
        "cases_2024.parquet": (2000, 1974, 26),
        "notes.json": (311, 309, 2),
        "shipments.csv": (362, 354, 8),
    }
    assert result.report["model_calls_made"] == 0


@pytest.mark.spark
def test_the_run_reads_back_and_reconciles_from_disk(first_run: tuple[RunResult, Any]) -> None:
    result, config = first_run
    inputs = {s.file: (config.path_of(s), s.kind) for s in config.declared()}
    lines = verify_run(result.folder, inputs)
    assert all(ok for _, ok, _ in lines), lines
    assert len(lines) == 5 + 4  # five tables, four sources


@pytest.mark.spark
def test_no_staging_folder_is_left_and_the_manifest_exists(
    first_run: tuple[RunResult, Any],
) -> None:
    result, config = first_run
    assert (result.folder / "manifest.json").is_file()
    assert [p.name for p in config.batch_dir.iterdir() if p.name.startswith(".staging")] == []


@pytest.mark.spark
def test_curated_cases_keep_one_row_per_case_id_across_both_files(
    first_run: tuple[RunResult, Any],
) -> None:
    result, _ = first_run
    cases = read_rows(result.folder / "curated" / "cases")
    ids = [r["case_id"] for r in cases]
    assert len(ids) == len(set(ids)) == 2364
    clashes = {"C-100010", "C-100020", "C-100030"}
    assert {r["source"] for r in cases if r["case_id"] in clashes} == {"cases.csv"}
    reasons = [r["reason"] for r in read_rows(result.folder / "quarantine")
               if r["reason"].endswith("is also in cases.csv; cases.csv wins")]  # fmt: skip
    assert len(reasons) == 3


@pytest.mark.spark
def test_candidates_are_cleared_capped_and_in_a_fixed_order(
    first_run: tuple[RunResult, Any],
) -> None:
    result, _ = first_run
    cases = {r["case_id"]: r for r in read_rows(result.folder / "curated" / "cases")}
    candidates = read_rows(result.folder / "review_candidates")
    assert len(candidates) == result.report["funnel"]["written"] == 116
    for c in candidates:
        fact = cases[c["case_id"]]
        assert fact["clearance"] == "CLEARED" and c["shipment_state"] != "STALE"
        assert c["note_words"] >= 3 and fact["source"] == "cases.csv"
    order = [(-c["days_overdue"], c["case_id"]) for c in candidates]
    assert order == sorted(order)
    held = [r for r in cases.values() if r["clearance"] == "HELD_STALE_SHIPMENT"]
    assert len(held) == result.report["funnel"]["held_stale_shipment"] == 24


@pytest.mark.spark
def test_a_smaller_cap_keeps_the_oldest_problems_and_says_what_it_left_out(
    spark: SparkSession, tmp_path: Path
) -> None:
    result, _ = _run(spark, tmp_path, max_candidates=10)
    funnel = result.report["funnel"]
    assert (funnel["written"], funnel["left_out_by_cap"]) == (10, 106)
    days = [r["days_overdue"] for r in read_rows(result.folder / "review_candidates")]
    assert days == sorted(days, reverse=True)


@pytest.mark.spark
def test_a_rerun_of_the_same_batch_is_idempotent(spark: SparkSession, tmp_path: Path) -> None:
    first, _ = _run(spark, tmp_path)
    a = snapshot(first.folder)
    second, config = _run(spark, tmp_path)
    b = snapshot(second.folder)
    rows = compare(a, b)
    assert all(same for _, _, _, same in rows), rows
    assert (a["attempt_id"], b["attempt_id"]) == ("A-001", "A-002")
    assert [p.name for p in config.batch_dir.iterdir() if p.is_dir()] == ["current"]


@pytest.mark.spark
def test_a_changed_rule_changes_the_hashes_and_the_rules_version(
    spark: SparkSession, tmp_path: Path
) -> None:
    first, _ = _run(spark, tmp_path)
    a = snapshot(first.folder)
    second, _ = _run(spark, tmp_path, max_candidates=50)
    b = snapshot(second.folder)
    assert a["batch_id"] == b["batch_id"] and a["rules_version"] != b["rules_version"]
    assert a["tables"]["review_candidates"]["sha256"] != b["tables"]["review_candidates"]["sha256"]
    assert a["tables"]["curated/cases"]["sha256"] == b["tables"]["curated/cases"]["sha256"]


@pytest.mark.spark
def test_a_halt_writes_evidence_and_leaves_the_last_good_run_alone(
    spark: SparkSession, tmp_path: Path
) -> None:
    good, config = _run(spark, tmp_path)
    before = table_facts(good.folder)
    halted, _ = _run(spark, tmp_path, max_quarantine_share=0.01)
    assert halted.outcome == "HALTED"
    assert (config.batch_dir / "halted" / "quality_report.json").is_file()
    assert (config.batch_dir / "halted" / "quarantine").is_dir()
    assert not (config.batch_dir / "halted" / "manifest.json").exists()
    assert table_facts(config.current) == before  # the last good run is untouched
    report = json.loads((config.batch_dir / "halted" / "quality_report.json").read_text())
    assert report["outcome"] == "HALTED" and report["model_calls_made"] == 0


@pytest.mark.spark
def test_a_missing_required_source_stops_before_spark_reads_anything(
    spark: SparkSession, tmp_path: Path
) -> None:
    data = tmp_path / "data"
    shutil.copytree(BATCH, data)
    (data / "notes.json").unlink()
    config = load_config(as_of=AS_OF, data_dir=data, out_root=tmp_path / "out")
    with pytest.raises(QualityGateFailed, match=r"required source missing: notes\.json"):
        CasePipelineJob(spark, config).run()
    assert not config.current.exists()


@pytest.mark.spark
def test_the_job_runs_without_the_history_file(spark: SparkSession, tmp_path: Path) -> None:
    result, _ = _run(spark, tmp_path, history=None)
    assert [s["source"] for s in result.report["sources"]] == [
        "cases.csv", "notes.json", "shipments.csv",
    ]  # fmt: skip
    assert len(read_rows(result.folder / "curated" / "cases")) == 390


# ---- the content hash looks at rows, not at files ----


@pytest.mark.unit
def test_content_hash_ignores_file_names_and_row_order(tmp_path: Path) -> None:
    import pyarrow as pa
    import pyarrow.parquet as pq

    rows = [{"case_id": "C-1", "n": 1}, {"case_id": "C-2", "n": 2}]
    for folder, data in (("a", rows), ("b", rows[::-1])):
        (tmp_path / folder).mkdir()
        pq.write_table(
            pa.Table.from_pylist(data), tmp_path / folder / f"part-{folder}-uuid.parquet"
        )
    assert content_hash(tmp_path / "a", ["case_id"]) == content_hash(tmp_path / "b", ["case_id"])
    pq.write_table(
        pa.Table.from_pylist([{"case_id": "C-1", "n": 1}, {"case_id": "C-2", "n": 3}]),
        tmp_path / "b" / "part-b-uuid.parquet",
    )
    assert content_hash(tmp_path / "a", ["case_id"]) != content_hash(tmp_path / "b", ["case_id"])


@pytest.mark.spark
def test_a_deleted_input_row_shows_up_in_the_reconciliation(
    first_run: tuple[RunResult, Any], tmp_path: Path
) -> None:
    result, config = first_run
    trimmed = tmp_path / "cases.csv"
    lines = (BATCH / "cases.csv").read_text(encoding="utf-8").splitlines()
    trimmed.write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
    inputs = {s.file: (config.path_of(s), s.kind) for s in config.declared()}
    inputs["cases.csv"] = (trimmed, "csv")
    failed = [name for name, ok, _ in verify_run(result.folder, inputs) if not ok]
    assert failed == ["reconcile cases.csv"]


@pytest.mark.spark
def test_stale_scans_are_older_than_the_limit(first_run: tuple[RunResult, Any]) -> None:
    result, _ = first_run
    rows = read_rows(result.folder / "curated" / "cases")
    assert all(
        (r["scan_age_days"] > 14) == (r["shipment_state"] == "STALE")
        for r in rows
        if r["has_shipment"]
    )
    assert F is not None  # pyspark functions are importable in the test module
