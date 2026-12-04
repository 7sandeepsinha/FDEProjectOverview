"""Break the Spark output on purpose and watch the parity check say so.

Usage: python scratch/s7_break_parity.py
Copies outputs/spark to a temp folder, changes two things in the copy, and runs the check on it.
"""

import shutil
import tempfile
from datetime import date
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from meridian_workbench.spark.parity import run_parity

source = Path("outputs/spark")
work = Path(tempfile.mkdtemp()) / "spark"
shutil.copytree(source, work)


def rewrite(folder: Path, change):  # type: ignore[no-untyped-def]
    rows = pq.read_table(folder).to_pylist()
    change(rows)
    for old in folder.iterdir():
        old.unlink()
    pq.write_table(pa.Table.from_pylist(rows), folder / "part-0.parquet")


def flip_one_status(rows: list[dict]) -> None:  # type: ignore[type-arg]
    victim = next(r for r in rows if r["source"] == "cases_2024.parquet" and r["order_status"] == "SHIPPED")
    print(f"changed {victim['case_id']}: SHIPPED -> DELIVERED")
    victim["order_status"] = "DELIVERED"


def reword_one_reason(rows: list[dict]) -> None:  # type: ignore[type-arg]
    victim = next(r for r in rows if "is not one of" in r["reason"])
    print(f"reworded the reason of row {victim['row_number']} in {victim['source']}")
    victim["reason"] = victim["reason"].replace("is not one of", "is not in")


rewrite(work / "curated" / "cases", flip_one_status)
rewrite(work / "rejected", reword_one_reason)
print()
for check in run_parity(Path("data"), Path("history/cases_2024.parquet"), work, as_of=date(2025, 3, 10), min_words=3, cap=200):
    print(f"{'PASS' if check.ok else 'FAIL'} {check.name} ({check.size} compared)")
    for line in check.differences:
        print("    " + line[:150])
