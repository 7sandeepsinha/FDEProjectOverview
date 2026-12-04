"""Prove that a rerun is safe: python -m meridian_workbench.spark.rerun_check

Run the same batch twice. Then compare what each attempt left behind: the batch id, the row counts,
the identifiers and the content hash of every table. An idempotent job gives the same answer to
the same question however many times it is asked. Only the attempt id may differ.
"""

import argparse
import json
from datetime import date
from pathlib import Path
from typing import Any

from meridian_workbench.config import load_settings
from meridian_workbench.run_files import TABLES, read_rows, table_facts
from meridian_workbench.spark.job import CasePipelineJob
from meridian_workbench.spark.job_config import load_config
from meridian_workbench.spark.session import build_session


def snapshot(run: Path) -> dict[str, Any]:
    """Everything a rerun must reproduce, from the files of one finished run. No Spark."""
    cases = read_rows(run / "curated" / "cases")
    quarantine = read_rows(run / "quarantine")
    candidates = read_rows(run / "review_candidates")
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    return {
        "batch_id": manifest["batch_id"],
        "attempt_id": manifest["attempt_id"],
        "rules_version": manifest["rules_version"],
        "tables": table_facts(run),
        "case_ids": sorted(r["case_id"] for r in cases),
        "quarantined": sorted(f"{r['source']}#{r['row_number']}" for r in quarantine),
        "candidate_ids": [r["case_id"] for r in candidates],
    }


def compare(a: dict[str, Any], b: dict[str, Any]) -> list[tuple[str, str, str, bool]]:
    """(what, first, second, same) rows. The attempt id is shown, and is allowed to differ."""
    rows: list[tuple[str, str, str, bool]] = [
        ("attempt id", a["attempt_id"], b["attempt_id"], True),
        ("batch id", a["batch_id"], b["batch_id"], a["batch_id"] == b["batch_id"]),
        (
            "rules version",
            a["rules_version"],
            b["rules_version"],
            a["rules_version"] == b["rules_version"],
        ),
    ]
    for name in TABLES:
        ta, tb = a["tables"][name], b["tables"][name]
        rows.append((f"{name} rows", str(ta["rows"]), str(tb["rows"]), ta["rows"] == tb["rows"]))
    for label, key in [
        ("case_ids", "case_ids"),
        ("quarantined rows", "quarantined"),
        ("candidate ids, in order", "candidate_ids"),
    ]:
        rows.append((f"{label}", str(len(a[key])), str(len(b[key])), a[key] == b[key]))
    for name in TABLES:
        ta, tb = a["tables"][name], b["tables"][name]
        rows.append((f"hash {name}", ta["sha256"], tb["sha256"], ta["sha256"] == tb["sha256"]))
    return rows


def print_comparison(rows: list[tuple[str, str, str, bool]]) -> bool:
    print(f"{'':28}{'first':>16}{'second':>16}  same")
    for what, first, second, same in rows:
        print(f"{what:28}{first:>16}{second:>16}  {'yes' if same else 'NO'}")
    ok = all(same for _, _, _, same in rows)
    print("IDEMPOTENT: " + ("yes" if ok else "NO"))
    return ok


def main() -> int:
    settings = load_settings()
    parser = argparse.ArgumentParser(description="Run one batch twice and compare.")
    parser.add_argument("--data", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--as-of", type=date.fromisoformat, default=settings.batch_date)
    args = parser.parse_args()
    spark = build_session("meridian-rerun")
    snaps = []
    for _ in range(2):
        config = load_config(as_of=args.as_of, data_dir=args.data, out_root=args.out)
        result = CasePipelineJob(spark, config).run()
        snaps.append(snapshot(result.folder))
    spark.stop()
    return 0 if print_comparison(compare(snaps[0], snaps[1])) else 1


if __name__ == "__main__":
    raise SystemExit(main())
