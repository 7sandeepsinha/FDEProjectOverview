"""Run only the first two stages and show what they hand on. Then lose a required source."""

import shutil
import tempfile
from datetime import date
from pathlib import Path

from meridian_workbench.errors import QualityGateFailed
from meridian_workbench.spark.job import CasePipelineJob
from meridian_workbench.spark.job_config import load_config
from meridian_workbench.spark.session import build_session

spark = build_session("s3-stages")
config = load_config(as_of=date(2025, 3, 10), out_root=Path(tempfile.mkdtemp()))
job = CasePipelineJob(spark, config)
raw = job.read()
print("1. read: " + ", ".join(f"{name} {df.count()} rows" for name, df in raw.items()))
print("   columns of cases:", raw["cases"].columns)
v = job.validate(raw)
print("2. validate:")
for s in v.sources:
    print(f"   {s['source']:20} input {s['input']:5}  accepted {s['accepted']:5}  quarantined {s['quarantined']:3}")
rejected = v.rejected[0]
print("   quarantine by source and category:")
rejected.groupBy("source", "category").count().orderBy("source", "category").show(truncate=False)
print("   the three cases that are in both files:")
(rejected.filter(rejected.reason.contains("cases.csv wins"))
    .select("source", "row_number", "reason").orderBy("row_number").show(truncate=False))

lost = Path(tempfile.mkdtemp()) / "data"
shutil.copytree(config.data_dir, lost)
(lost / "notes.json").unlink()
try:
    CasePipelineJob(spark, load_config(as_of=date(2025, 3, 10), data_dir=lost, out_root=config.out_root)).read()
except QualityGateFailed as halt:
    print("3. notes.json removed ->", f"HALTED: {halt}")
spark.stop()
