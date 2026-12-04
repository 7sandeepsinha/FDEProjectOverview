"""select, filter, withColumn, rename, drop, dates, statuses, nulls. All native, all lazy.

Usage: python scratch/s4_transform.py
"""

from pyspark.sql import functions as F

from meridian_workbench.spark.session import build_session

spark = build_session("s4-transform")
hist = spark.read.parquet("history/cases_2024.parquet")

print("1. select and filter: open cases, three columns")
hist.select("caseId", "statusCode", "promised").filter(F.upper(F.trim("statusCode")) == "OPEN").show(3)

print("2. rename and drop: the old names out, the agent column gone")
tidy = hist.withColumnRenamed("caseId", "case_id").withColumnRenamed("orderId", "order_id")
tidy = tidy.drop("agent", "region", "closedOn")
print("   columns:", tidy.columns)

print("\n3. status normalisation: trim and upper-case, then count each code")
tidy.withColumn("code", F.upper(F.trim("statusCode"))).groupBy("code").count().orderBy("code").show()

print("4. dates: strict parsing raises, try_to_timestamp returns null, cast is too forgiving")
texts = spark.createDataFrame(
    [("2025-03-07",), ("2025-02-30",), ("07/03/2025",), ("2025-3-7",)], "d string"
)
texts.select(
    "d",
    F.try_to_timestamp("d", F.lit("yyyy-MM-dd")).cast("date").alias("try_to_timestamp"),
    F.col("d").try_cast("date").alias("try_cast"),
).show()
try:
    texts.select(F.to_date("d", "yyyy-MM-dd")).collect()
except Exception as error:
    print("   to_date on the same text:", str(error).splitlines()[0][:118])

print("\n5. nulls: count them, do not drop them in silence")
nulls = [F.count(F.when(F.col(c).isNull(), 1)).alias(c) for c in ("caseId", "statusCode", "promised")]
hist.select(*nulls).show()
print(f"   rows: {hist.count()};  after dropna(): {hist.dropna().count()}  (the rows with a null anywhere)")
print(f"   rows with a null promised date: {hist.filter(F.col('promised').isNull()).count()}")
spark.stop()
