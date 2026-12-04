"""Lazy transformations, actions, jobs, and the plan. What triggers computation, with a counter.

Usage: python scratch/s5_lazy.py
"""

import contextlib
import io
import time

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F

from meridian_workbench.spark.schemas import CASES_SCHEMA
from meridian_workbench.spark.session import build_session

spark = build_session("s5-lazy")
tracker = spark.sparkContext.statusTracker()


def plan(df: DataFrame) -> None:
    """Print the physical plan with every line cut at 100 characters, so it fits on a slide."""
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        df.explain()
    for line in buffer.getvalue().splitlines():
        print(line if len(line) <= 100 else line[:97] + "...")


def jobs() -> int:
    return len(tracker.getJobIdsForGroup())


print(f"jobs run so far: {jobs()}")
t0 = time.perf_counter()
raw = spark.read.csv("scratch/export/cases.csv", header=True, schema=CASES_SCHEMA)
shipped = raw.filter(F.col("order_status") == "SHIPPED")
slim = shipped.select("case_id", "promised_date")
print(f"1. read, filter, select: {time.perf_counter() - t0:.2f} s; jobs run: {jobs()}")
print("   the plan so far (explain() is not an action either):")
plan(slim)

t1 = time.perf_counter()
n = slim.count()
print(f"2. count() is an action: {n} rows in {time.perf_counter() - t1:.2f} s; jobs run: {jobs()}")
t2 = time.perf_counter()
slim.count()
print(f"3. the same count() again: {time.perf_counter() - t2:.2f} s; jobs run: {jobs()}  (nothing was kept)")
slim.cache()
slim.count()
t3 = time.perf_counter()
slim.count()
print(f"4. after cache() and one count: {time.perf_counter() - t3:.2f} s; jobs run: {jobs()}")

print("\n5. the plan for 'first row per case_id' (a window): find Exchange")
by_case = Window.partitionBy("case_id").orderBy("promised_date")
plan(raw.withColumn("nth", F.row_number().over(by_case)).filter("nth = 1").select("case_id"))
spark.stop()
