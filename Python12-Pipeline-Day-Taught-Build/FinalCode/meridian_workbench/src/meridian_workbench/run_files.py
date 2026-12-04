"""Read a finished run, with pyarrow only. No Spark, no model.

Both sides of the hand-off use this file: the Spark job writes a manifest with these hashes, and the
Python steps that come after (the AI step, the publish gate, the operator view) read the tables
back and refuse a run whose manifest is missing or does not match. Content hashes are taken over
the ROWS (sorted, as text), never over the files: Spark gives every part file a new random name.
"""

import csv
import hashlib
import json
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

TABLES: dict[str, list[str]] = {
    "curated/cases": ["case_id"],
    "curated/notes": ["source", "position"],
    "curated/shipments": ["order_id"],
    "quarantine": ["source", "row_number", "category"],
    "review_candidates": ["days_overdue", "case_id"],
}


def read_rows(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = pq.read_table(path).to_pylist()
    return rows


def content_hash(path: Path, sort_by: list[str]) -> str:
    """Hash of the rows, not the files: sorted by key, written as text, then sha256."""
    rows = read_rows(path)
    rows.sort(key=lambda r: tuple("" if r.get(k) is None else str(r.get(k)) for k in sort_by))
    text = json.dumps(rows, sort_keys=True, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def table_facts(run: Path) -> dict[str, dict[str, Any]]:
    """Rows and content hash of every table in a run folder."""
    return {
        name: {"rows": len(read_rows(run / name)), "sha256": content_hash(run / name, keys)}
        for name, keys in TABLES.items()
    }


def write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")


def count_input_rows(path: Path, kind: str) -> int:
    """How many data rows a source holds, counted by plain Python (not by Spark)."""
    if kind == "csv":
        with open(path, newline="", encoding="utf-8") as f:
            return max(sum(1 for _ in csv.reader(f)) - 1, 0)
    if kind == "json":
        return len(json.loads(path.read_text(encoding="utf-8")))
    return int(pq.read_metadata(path).num_rows)


def verify_run(run: Path, inputs: dict[str, tuple[Path, str]]) -> list[tuple[str, bool, str]]:
    """Read a finished run back, with pyarrow only, and check it against its manifest.

    inputs: {source file name: (path, kind)}. Returns (check, ok, detail) lines.
    """
    manifest_path = run / "manifest.json"
    if not manifest_path.is_file():
        return [("manifest", False, "no manifest.json: this run is unfinished, do not read it")]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    lines: list[tuple[str, bool, str]] = []
    facts = table_facts(run)
    for name, now in facts.items():
        then = manifest["tables"][name]
        ok = now == then
        lines.append((f"table {name}", ok, f"{now['rows']} rows, hash {now['sha256']}"))
    cases = read_rows(run / "curated" / "cases")
    quarantine = read_rows(run / "quarantine")
    accepted: dict[str, int] = {}
    for table in (
        cases,
        read_rows(run / "curated" / "notes"),
        read_rows(run / "curated" / "shipments"),
    ):
        for row in table:
            accepted[row["source"]] = accepted.get(row["source"], 0) + 1
    bad: dict[str, int] = {}
    for row in quarantine:
        bad[row["source"]] = bad.get(row["source"], 0) + 1
    for file_name, (path, kind) in inputs.items():
        total = count_input_rows(path, kind)
        a, b = accepted.get(file_name, 0), bad.get(file_name, 0)
        lines.append(
            (
                f"reconcile {file_name}",
                a + b == total,
                f"{a} accepted + {b} quarantined, input {total}",
            )
        )
    return lines
