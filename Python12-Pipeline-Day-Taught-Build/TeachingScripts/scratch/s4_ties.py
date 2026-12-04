"""The same top-N, with and without a tie-break, under different partitioning."""

import tempfile
from datetime import date
from pathlib import Path

from pyspark.sql import functions as F

from meridian_workbench.spark.job import CasePipelineJob
from meridian_workbench.spark.job_config import load_config
from meridian_workbench.spark.joins import CLEARED
from meridian_workbench.spark.session import build_session

spark = build_session("s4-ties")
config = load_config(as_of=date(2025, 3, 10), out_root=Path(tempfile.mkdtemp()))
job = CasePipelineJob(spark, config)
v = job.validate(job.read())
t = job.transform(v)
j = job.join(t)
cleared = j.table.filter(F.col("clearance") == CLEARED).select("case_id", "days_overdue").cache()
CAP = 40
print(f"cleared candidates: {cleared.count()}; cap {CAP}")
last = cleared.orderBy(F.col("days_overdue").desc(), "case_id").limit(CAP).agg(F.min("days_overdue")).first()[0]
at_edge = cleared.filter(F.col("days_overdue") == last).count()
print(f"the cap cuts inside days_overdue = {last}: {at_edge} cases share that value\n")

def top(parts: int, tie_break: bool) -> list[str]:
    ordered = cleared.repartition(parts)
    key = [F.col("days_overdue").desc()] + ([F.col("case_id")] if tie_break else [])
    return sorted(r["case_id"] for r in ordered.orderBy(*key).limit(CAP).collect())

for tie in (False, True):
    name = "order by days_overdue, case_id" if tie else "order by days_overdue only        "
    picks = {p: top(p, tie) for p in (1, 3, 7)}
    diffs = {p: len(set(picks[p]) ^ set(picks[1])) // 2 for p in (3, 7)}
    verdict = "the same 40" if not any(diffs.values()) else "DIFFERENT picks"
    print(f"{name}  partitions 1, 3, 7: {verdict}; cases swapped against 1 partition: "
          f"3 -> {diffs[3]}, 7 -> {diffs[7]}")
spark.stop()
