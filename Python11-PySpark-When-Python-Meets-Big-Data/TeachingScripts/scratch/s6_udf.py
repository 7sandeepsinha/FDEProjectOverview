"""Native expression, Python UDF, pandas UDF: one job, three ways, same answer.

Usage: python scratch/s6_udf.py scratch/export/cases.csv
The job: days overdue (never below zero) for 200,000 cases. Seconds are measured on THIS machine (2 cores) and will
differ on yours; the order of the three is what to look at.
"""

import contextlib
import io
import sys
import time
from datetime import date

import pandas as pd
from pyspark.sql import functions as F
from pyspark.sql.functions import pandas_udf, udf
from pyspark.sql.types import IntegerType

from meridian_workbench.spark.schemas import CASES_SCHEMA
from meridian_workbench.spark.session import build_session

AS_OF = date(2025, 3, 10)
spark = build_session("s6-udf")
raw = spark.read.csv(sys.argv[1], header=True, schema=CASES_SCHEMA)
cases = raw.withColumn("promised", F.try_to_timestamp("promised_date", F.lit("yyyy-MM-dd")).cast("date"))
cases = cases.filter("promised is not null").cache()
print("rows:", cases.count())


def overdue_python(promised: date) -> int:
    return max(0, (AS_OF - promised).days)


python_udf = udf(overdue_python, IntegerType())


@pandas_udf(IntegerType())  # type: ignore[call-overload]
def pandas_overdue(promised: pd.Series) -> pd.Series:
    return (pd.Timestamp(AS_OF) - pd.to_datetime(promised)).dt.days.clip(lower=0).astype("int32")


native = F.greatest(F.datediff(F.lit(AS_OF.isoformat()).cast("date"), F.col("promised")), F.lit(0))
variants = [("native expression", native), ("python udf", python_udf("promised")), ("pandas udf", pandas_overdue("promised"))]
cases.select(native.alias("d")).agg(F.sum("d")).collect()  # warm-up, not timed
print(f"{'way':20} {'sum of days':>12} {'seconds':>8}")
for name, column in variants:
    start = time.perf_counter()
    total = cases.select(column.alias("d")).agg(F.sum("d")).first()
    assert total is not None
    print(f"{name:20} {total[0]:>12} {time.perf_counter() - start:>8.2f}")
print("\nplan of the Python UDF version: find BatchEvalPython")
buffer = io.StringIO()
with contextlib.redirect_stdout(buffer):
    cases.select(python_udf("promised").alias("d")).explain()
for line in buffer.getvalue().splitlines()[:4]:
    print(line if len(line) <= 100 else line[:97] + "...")
spark.stop()
