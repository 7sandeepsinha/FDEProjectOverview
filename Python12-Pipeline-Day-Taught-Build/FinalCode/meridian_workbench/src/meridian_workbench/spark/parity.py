"""Prove that Spark and Python agree: python -m meridian_workbench.spark.parity

The trusted side is the Python code of Classes 1 to 10, unchanged: judge.py, reconcile.py,
rules.py and eligibility.py. The other side is what the Spark slice wrote, read back with pyarrow
so that no Spark code is involved in the reading. Four things must be equal: identifiers,
mappings, counts and rejection reasons. Anything else would be a second system, not a second engine.
"""

import argparse
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

from meridian_workbench.config import load_settings
from meridian_workbench.domain import Ledger, SourceEvidence, SupportCase
from meridian_workbench.eligibility import skip_reason
from meridian_workbench.file_adapters import CsvFileSource, JsonListFileSource
from meridian_workbench.judge import iter_cases, load_notes, load_shipments
from meridian_workbench.legacy import map_legacy_status
from meridian_workbench.memory_adapters import MemoryRecordSource
from meridian_workbench.reconcile import iter_unique_cases
from meridian_workbench.rules import needs_attention

HISTORY_NAME = "cases_2024.parquet"


@dataclass(frozen=True)
class Check:
    name: str
    size: int
    differences: list[str]

    @property
    def ok(self) -> bool:
        return not self.differences


def read_table(path: Path) -> list[dict[str, Any]]:
    """A Parquet folder as a list of dicts, with pyarrow. Spark is not involved."""
    rows: list[dict[str, Any]] = pq.read_table(path).to_pylist()
    return rows


def python_cases(source: Any) -> tuple[list[tuple[int, SupportCase]], Ledger]:
    ledger = Ledger(source.name)
    kept = list(iter_unique_cases(iter_cases(source, ledger), ledger, "first_wins"))
    return kept, ledger


def history_source(path: Path) -> MemoryRecordSource:
    """The old Parquet, mapped onto the current contract with the same Python table."""
    rows = pq.read_table(path).to_pylist()
    items = [
        {
            "case_id": r["caseId"],
            "order_id": r["orderId"],
            "order_status": map_legacy_status(r["statusCode"]),
            "promised_date": None if r["promised"] is None else r["promised"].isoformat(),
        }
        for r in rows
    ]
    return MemoryRecordSource(path.name, items, first_position=1)


def _diff(label: str, python: Sequence[Any], spark: Sequence[Any]) -> list[str]:
    if list(python) == list(spark):
        return []
    sp, py = set(spark), set(python)
    only_py = [x for x in python if x not in sp][:2]
    only_sp = [x for x in spark if x not in py][:2]
    return [
        f"{label}: python {len(python)} vs spark {len(spark)}; "
        f"only python {only_py}; only spark {only_sp}"
    ]


def run_parity(
    data_dir: Path, history: Path | None, out: Path, *, as_of: date, min_words: int, cap: int
) -> list[Check]:
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    spark_counts = {row["source"]: row for row in manifest["files"]}
    curated = read_table(out / "curated" / "cases")
    rejected = read_table(out / "rejected")
    sp_notes = read_table(out / "curated" / "notes")
    sp_ships = read_table(out / "curated" / "shipments")
    sp_cands = read_table(out / "review_candidates")

    sources: list[Any] = [CsvFileSource(data_dir / "cases.csv")]
    if history is not None:
        sources.append(history_source(history))
    py: dict[str, tuple[list[tuple[int, SupportCase]], Ledger]] = {}
    for source in sources:
        py[source.name] = python_cases(source)
    notes, notes_ledger = load_notes(JsonListFileSource(data_dir / "notes.json"))
    ships, ships_ledger = load_shipments(CsvFileSource(data_dir / "shipments.csv"))

    py_rejects: list[tuple[Any, ...]] = []
    py_counts: dict[str, tuple[int, int, int]] = {}
    for name, (_, ledger) in py.items():
        py_counts[name] = (ledger.input_rows, ledger.accepted, len(ledger.rejected))
        py_rejects += [(r.source, r.row_number, str(r.category), r.reason) for r in ledger.rejected]
    for name, ledger in (("notes.json", notes_ledger), ("shipments.csv", ships_ledger)):
        py_counts[name] = (ledger.input_rows, ledger.accepted, len(ledger.rejected))
        py_rejects += [(r.source, r.row_number, str(r.category), r.reason) for r in ledger.rejected]
    sp_rejects = [(r["source"], r["row_number"], r["category"], r["reason"]) for r in rejected]

    sp_counts = {n: (c["input"], c["accepted"], c["quarantined"]) for n, c in spark_counts.items()}
    parquet_counts = {
        n: (
            sum(1 for r in curated if r["source"] == n),
            sum(1 for r in rejected if r["source"] == n),
        )
        for n in py
    }
    count_diffs = _diff("counts", sorted(py_counts.items()), sorted(sp_counts.items()))
    for n, (acc, rej) in parquet_counts.items():
        if (acc, rej) != (py_counts[n][1], py_counts[n][2]):
            count_diffs.append(f"{n}: parquet holds {acc} curated and {rej} rejected")
    ids: list[str] = []
    id_diffs: list[str] = []
    for name, (kept, _) in py.items():
        want = sorted(case.case_id for _, case in kept)
        got = sorted(r["case_id"] for r in curated if r["source"] == name)
        ids += want
        id_diffs += _diff(f"case ids {name}", want, got)
    for label, want_n, got_n in (
        ("note ids", sorted(n.note_id for n in notes), sorted(r["note_id"] for r in sp_notes)),
        ("shipment order ids", sorted(ships), sorted(r["order_id"] for r in sp_ships)),
    ):
        ids += want_n
        id_diffs += _diff(label, want_n, got_n)

    map_diffs: list[str] = []
    mapped = 0
    for name, (kept, _) in py.items():
        want_map = {}
        for _, case in kept:
            decision = needs_attention(case, as_of)
            want_map[case.case_id] = (
                str(case.order_status),
                str(decision.reason),
                decision.days_overdue,
            )
        got_map = {
            r["case_id"]: (r["order_status"], r["attention_reason"], r["days_overdue"])
            for r in curated
            if r["source"] == name
        }
        mapped += len(want_map)
        if want_map != got_map:
            bad = [k for k in want_map if want_map[k] != got_map.get(k)][:2]
            map_diffs.append(f"{name}: {len(bad)}+ cases differ, e.g. {bad}")

    by_case: dict[str, SourceEvidence] = {}
    for item in notes:
        by_case[item.case_id] = item  # the last note in the file wins
    first_name = sources[0].name
    want_cands: list[tuple[Any, ...]] = []
    for row_number, case in py[first_name][0]:
        decision = needs_attention(case, as_of)
        note = by_case.get(case.case_id)
        if decision.needs_attention and note is not None and skip_reason(note, min_words) is None:
            want_cands.append((-decision.days_overdue, case.case_id, row_number, note.note_id))
    want_list = [(c, r, n) for _, c, r, n in sorted(want_cands)[:cap]]
    got_list = [(r["case_id"], r["case_row"], r["note_id"]) for r in sp_cands]
    cand_diffs = _diff("review candidates", want_list, got_list)

    return [
        Check("counts", len(py_counts), count_diffs),
        Check("identifiers", len(ids), id_diffs),
        Check("mappings", mapped, map_diffs),
        Check(
            "rejection reasons",
            len(py_rejects),
            _diff("reasons", sorted(py_rejects), sorted(sp_rejects)),
        ),
        Check("review candidates", len(want_list), cand_diffs),
    ]


def main() -> int:
    settings = load_settings()
    parser = argparse.ArgumentParser(description="Prove Python-Spark parity.")
    parser.add_argument("--data", type=Path, default=settings.data_dir)
    parser.add_argument("--history", type=Path, default=Path("history") / HISTORY_NAME)
    parser.add_argument("--no-history", action="store_true")
    parser.add_argument("--out", type=Path, default=Path("outputs/spark"))
    parser.add_argument("--as-of", type=date.fromisoformat, default=settings.batch_date)
    parser.add_argument("--max-candidates", type=int, default=settings.max_calls_per_run or 200)
    args = parser.parse_args()
    checks = run_parity(
        args.data, None if args.no_history else args.history, args.out,
        as_of=args.as_of, min_words=settings.min_note_words, cap=args.max_candidates,
    )  # fmt: skip
    for check in checks:
        print(f"{'PASS' if check.ok else 'FAIL'} {check.name} ({check.size} compared)")
        for line in check.differences:
            print("    " + line)
    ok = all(check.ok for check in checks)
    print("PARITY:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
