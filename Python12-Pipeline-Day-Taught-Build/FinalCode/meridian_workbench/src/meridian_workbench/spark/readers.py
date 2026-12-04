"""Readers: files in, DataFrames out, with a row number that matches the Python readers.

Spark does not number rows. The Python side reports "row 5" for a bad line, so the Spark side
must be able to say the same thing. zipWithIndex numbers rows in partition order, which for one
file is file order. CSV rows count from 2 (line 1 is the header); notes and Parquet rows from 1.
"""

from pathlib import Path

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import LongType, StructField, StructType

from meridian_workbench.legacy import LEGACY_STATUS_MAP
from meridian_workbench.spark.judge import strip
from meridian_workbench.spark.schemas import (
    CASES_SCHEMA,
    HISTORY_SCHEMA,
    NOTES_SCHEMA,
    SHIPMENTS_SCHEMA,
)


def with_row_numbers(df: DataFrame, first: int) -> DataFrame:
    """Put a row_number column first. The rows are not reordered."""
    fields = [StructField("row_number", LongType(), False), *df.schema.fields]
    numbered = df.rdd.zipWithIndex().map(lambda pair: (pair[1] + first, *pair[0]))
    return df.sparkSession.createDataFrame(numbered, StructType(fields))


def read_cases_csv(spark: SparkSession, path: Path) -> DataFrame:
    raw = spark.read.csv(str(path), header=True, schema=CASES_SCHEMA, mode="PERMISSIVE")
    return with_row_numbers(raw, first=2)


def read_shipments_csv(spark: SparkSession, path: Path) -> DataFrame:
    raw = spark.read.csv(str(path), header=True, schema=SHIPMENTS_SCHEMA, mode="PERMISSIVE")
    return with_row_numbers(raw, first=2)


def read_notes_json(spark: SparkSession, path: Path) -> DataFrame:
    """notes.json is one JSON list over many lines, so multiLine is required."""
    raw = spark.read.json(str(path), schema=NOTES_SCHEMA, multiLine=True)
    return with_row_numbers(raw, first=1)


def legacy_status_expression(column: str) -> F.Column:
    """Trim, upper-case, map. Unknown codes pass through so the judge can name them."""
    pairs = [F.lit(x) for kv in LEGACY_STATUS_MAP.items() for x in kv]
    mapping = F.create_map(*pairs)
    cleaned = F.upper(strip(column))
    return F.coalesce(mapping[cleaned], cleaned)


def read_cases_history(spark: SparkSession, path: Path) -> DataFrame:
    """The old system's Parquet, renamed and mapped onto today's four contract fields."""
    raw = spark.read.schema(HISTORY_SCHEMA).parquet(str(path))
    return with_row_numbers(
        raw.withColumnRenamed("caseId", "case_id")
        .withColumnRenamed("orderId", "order_id")
        .withColumn("order_status", legacy_status_expression("statusCode"))
        .withColumn("promised_date", F.date_format("promised", "yyyy-MM-dd"))
        .drop("statusCode", "promised", "closedOn", "agent", "region")
        .select("case_id", "order_id", "order_status", "promised_date"),
        first=1,
    )
