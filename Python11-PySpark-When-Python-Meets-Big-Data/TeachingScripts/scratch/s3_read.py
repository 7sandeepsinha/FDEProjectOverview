"""Read the familiar CSV, the notes list and the historical Parquet. Inferred against explicit.

Usage: python scratch/s3_read.py
"""

from pathlib import Path

from meridian_workbench.spark.readers import read_cases_history
from meridian_workbench.spark.schemas import CASES_SCHEMA
from meridian_workbench.spark.session import build_session

spark = build_session("s3-read")
clean, dirty = "data/cases.csv", "fixtures/spark_dirty/cases.csv"

print("1. INFERRED schema: the same column, two files")
for path in (clean, dirty):
    got = spark.read.csv(path, header=True, inferSchema=True)
    print(f"   {path:32} promised_date is {dict(got.dtypes)['promised_date']}")

print("\n2. EXPLICIT schema: the same answer for both files")
for path in (clean, dirty):
    got = spark.read.csv(path, header=True, schema=CASES_SCHEMA)
    print(f"   {path:32} promised_date is {dict(got.dtypes)['promised_date']}, count {got.count()}")
spark.read.csv(clean, header=True, schema=CASES_SCHEMA).printSchema()
spark.read.csv(dirty, header=True, schema=CASES_SCHEMA).show(5, truncate=False)

print("3. notes.json is one JSON list over many lines")
spark.read.json("data/notes.json").show(truncate=False)
spark.read.json("data/notes.json", multiLine=True).show(truncate=False)

print("4. The historical Parquet carries its own schema and the old system's names")
hist = spark.read.parquet("history/cases_2024.parquet")
hist.printSchema()
hist.show(4, truncate=False)
print("rows:", hist.count())
print("\n5. After the history reader: today's names, today's statuses, no agent column")
read_cases_history(spark, Path("history/cases_2024.parquet")).show(4, truncate=False)
spark.stop()
