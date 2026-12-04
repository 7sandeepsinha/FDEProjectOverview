"""Explicit schemas. Every text source is read as strings, so a bad value stays visible.

If Spark guessed the types, a date column with one bad row would become a string column, and a
clean file would become a date column. The schema would then depend on the data. We say it once.
"""

from pyspark.sql.types import (
    DateType,
    LongType,
    StringType,
    StructField,
    StructType,
)

CASES_SCHEMA = StructType(
    [
        StructField("case_id", StringType()),
        StructField("order_id", StringType()),
        StructField("order_status", StringType()),
        StructField("promised_date", StringType()),
    ]
)

NOTES_SCHEMA = StructType(
    [
        StructField("note_id", StringType()),
        StructField("case_id", StringType()),
        StructField("text", StringType()),
    ]
)

SHIPMENTS_SCHEMA = StructType(
    [
        StructField("order_id", StringType()),
        StructField("carrier", StringType()),
        StructField("shipment_status", StringType()),
        StructField("last_scan_date", StringType()),
    ]
)

# The historical Parquet file has its own names and types (see make_history.py). It is NOT
# the current contract: the history reader renames, maps and casts it onto the current one.
HISTORY_SCHEMA = StructType(
    [
        StructField("caseId", StringType()),
        StructField("orderId", StringType()),
        StructField("statusCode", StringType()),
        StructField("promised", DateType()),
        StructField("closedOn", DateType()),
        StructField("agent", StringType()),
        StructField("region", StringType()),
    ]
)

# What a reader hands to the judge: the four contract fields as text, plus where the row was.
JUDGE_INPUT_FIELDS = ["row_number", "case_id", "order_id", "order_status", "promised_date"]

REJECTED_SCHEMA = StructType(
    [
        StructField("source", StringType()),
        StructField("row_number", LongType()),
        StructField("category", StringType()),
        StructField("reason", StringType()),
    ]
)
