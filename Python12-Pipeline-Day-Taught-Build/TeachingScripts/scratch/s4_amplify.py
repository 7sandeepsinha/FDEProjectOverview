"""Join amplification, measured: the same left join with and without aggregating first."""

from datetime import date
from pathlib import Path
import tempfile

from pyspark.sql import functions as F

from meridian_workbench.spark.job import CasePipelineJob
from meridian_workbench.spark.job_config import load_config
from meridian_workbench.spark.joins import aggregate_notes
from meridian_workbench.spark.session import build_session

spark = build_session("s4-amplify")
config = load_config(as_of=date(2025, 3, 10), out_root=Path(tempfile.mkdtemp()))
job = CasePipelineJob(spark, config)
v = job.validate(job.read())
cases = v.curated["cases"]
notes = v.curated["notes"].withColumnRenamed("text", "note_text")
print(f"cases.csv accepted: {cases.count()} rows, {cases.select('case_id').distinct().count()} distinct case_id")
print(f"notes accepted:     {notes.count()} rows for {notes.select('case_id').distinct().count()} distinct case_id")
per_case = notes.groupBy("case_id").count()
print("notes per case:     " + ", ".join(f"{r['count']} notes: {r['n']} cases" for r in
      per_case.groupBy("count").agg(F.count('*').alias('n')).orderBy("count").collect()))
raw_join = cases.join(notes, "case_id", "left")
print(f"\nLEFT JOIN raw notes:        {raw_join.count()} rows out for {cases.count()} cases in  (x{raw_join.count() / cases.count():.3f})")
agg_join = cases.join(aggregate_notes(v.curated["notes"]), "case_id", "left")
print(f"LEFT JOIN aggregated notes: {agg_join.count()} rows out for {cases.count()} cases in  (x{agg_join.count() / cases.count():.3f})")
c_with = raw_join.filter(F.col("note_id").isNotNull()).select("case_id").distinct().count()
print(f"\nwith the raw join, 'how many cases have a note' counts {raw_join.filter(F.col('note_id').isNotNull()).count()} rows;"
      f" the true answer is {c_with} cases")
print("a case with three notes, raw:")
raw_join.filter(F.col("case_id") == "C-2000").select("case_id", "note_id", "note_position" if "note_position" in raw_join.columns else "position").show(truncate=False)
spark.stop()
