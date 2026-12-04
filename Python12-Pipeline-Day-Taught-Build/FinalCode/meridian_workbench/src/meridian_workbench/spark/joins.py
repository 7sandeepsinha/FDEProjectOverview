"""Aggregate first, then join. Facts about each side are made one row per key BEFORE they meet.

A join multiplies rows when the right side has two rows for one key. A case with three notes would
become three rows, and a count of cases would quietly be a count of notes. So notes become one row
per case_id (the newest note, and how many there were) and shipments become one row per order_id,
and only then are they joined, with a LEFT join so that a case with no note or no shipment stays.
"""

from datetime import date

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F

from meridian_workbench.spark.candidates import word_count

HISTORICAL, NOT_FLAGGED, NO_NOTE, SHORT_NOTE, HELD, CLEARED = (
    "HISTORICAL",
    "NOT_FLAGGED",
    "NO_NOTE",
    "SHORT_NOTE",
    "HELD_STALE_SHIPMENT",
    "CLEARED",
)
FRESH, STALE, MISSING = "FRESH", "STALE", "MISSING"


def aggregate_notes(notes: DataFrame) -> DataFrame:
    """One row per case_id: the newest note and the number of notes.

    Newest means the highest position in the file. note_id breaks a tie, so that the answer does
    not depend on how Spark happened to split the rows.
    """
    by_case = Window.partitionBy("case_id")
    newest_first = by_case.orderBy(F.col("position").desc(), F.col("note_id").asc())
    return (
        notes.withColumnRenamed("text", "note_text")
        .withColumn("note_count", F.count("*").over(by_case))
        .withColumn("nth", F.row_number().over(newest_first))
        .filter(F.col("nth") == 1)
        .select("case_id", "note_id", "note_text", F.col("position").alias("note_position"),
                "note_count")
    )  # fmt: skip


def shipment_facts(shipments: DataFrame, as_of: date, max_age_days: int) -> DataFrame:
    """One row per order_id (the judge already kept the first), with its age and FRESH or STALE."""
    age = F.datediff(F.lit(as_of.isoformat()).cast("date"), F.col("last_scan_date"))
    return shipments.select(
        "order_id",
        "shipment_status",
        age.alias("scan_age_days"),
        F.when(age > max_age_days, F.lit(STALE)).otherwise(F.lit(FRESH)).alias("ship_state"),
    )


def join_facts(cases: DataFrame, notes_one: DataFrame, ships_one: DataFrame) -> DataFrame:
    """cases LEFT JOIN notes LEFT JOIN shipments, then the completeness flags."""
    joined = cases.join(notes_one, "case_id", "left").join(ships_one, "order_id", "left")
    return (
        joined.withColumn("has_note", F.col("note_id").isNotNull())
        .withColumn("has_shipment", F.col("shipment_status").isNotNull())
        .withColumn("shipment_state", F.coalesce(F.col("ship_state"), F.lit(MISSING)))
        .drop("ship_state")
    )


def with_clearance(joined: DataFrame, *, min_words: int, hold_states: tuple[str, ...]) -> DataFrame:
    """Why each case may or may not go to a model. The first reason that applies wins.

    Rows from the old system's file are HISTORICAL: they are curated and flagged like any case, but
    the old system never sent notes or shipments, so they are not part of what a model may read.
    """
    words = F.when(F.col("has_note"), word_count("note_text"))
    short = F.lit(min_words > 0) & (words < min_words)
    held = F.col("shipment_state").isin(list(hold_states))
    return joined.withColumn("note_words", words).withColumn(
        "clearance",
        F.when(F.col("source") != "cases.csv", F.lit(HISTORICAL))
        .when(~F.col("needs_attention"), F.lit(NOT_FLAGGED))
        .when(~F.col("has_note"), F.lit(NO_NOTE))
        .when(short, F.lit(SHORT_NOTE))
        .when(held, F.lit(HELD))
        .otherwise(F.lit(CLEARED)),
    )
