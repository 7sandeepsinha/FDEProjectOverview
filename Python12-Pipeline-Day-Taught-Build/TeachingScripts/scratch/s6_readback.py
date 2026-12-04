"""Read a finished run back with pyarrow only (no Spark), and reconcile it to the inputs."""

import sys
from pathlib import Path

from meridian_workbench.run_files import verify_run

run = Path(sys.argv[1])
data = Path("fixtures/batch_b12")
inputs = {
    "cases.csv": (data / "cases.csv", "csv"),
    "notes.json": (data / "notes.json", "json"),
    "shipments.csv": (data / "shipments.csv", "csv"),
    "cases_2024.parquet": (Path("history/cases_2024.parquet"), "parquet"),
}
assert "pyspark" not in sys.modules
for check, ok, detail in verify_run(run, inputs):
    print(f"{'PASS' if ok else 'FAIL'}  {check:34} {detail}")
print("pyspark imported:", "pyspark" in sys.modules)
