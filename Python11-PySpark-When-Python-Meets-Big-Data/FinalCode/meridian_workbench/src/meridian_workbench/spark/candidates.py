"""Attention rules and review candidates, as expressions. Spark prepares; it never asks a model.

The rules are the ones in rules.py and eligibility.py, written for columns. The output is a small,
bounded table that the next class reads. Nothing here calls a model, and nothing may.
"""

from datetime import date

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F

from meridian_workbench.domain import AttentionReason, OrderStatus
from meridian_workbench.eligibility import SKIPPED_SHORT

CLOSED = [OrderStatus.DELIVERED.value, OrderStatus.CANCELLED.value]
ELIGIBLE, SHORT, NO_NOTE = "ELIGIBLE", "SKIPPED_SHORT", "NO_NOTE"


def with_attention(cases: DataFrame, as_of: date) -> DataFrame:
    """Add attention_reason, needs_attention and days_overdue (rules.needs_attention, in bulk)."""
    days = F.datediff(F.lit(as_of.isoformat()).cast("date"), F.col("promised_date"))
    reason = (
        F.when(F.col("order_status").isin(CLOSED), F.lit(AttentionReason.CLOSED.value))
        .when(days > 0, F.lit(AttentionReason.OVERDUE_NOT_CLOSED.value))
        .otherwise(F.lit(AttentionReason.ON_TIME.value))
    )
    return (
        cases.withColumn("attention_reason", reason)
        .withColumn(
            "needs_attention",
            F.col("attention_reason") == AttentionReason.OVERDUE_NOT_CLOSED.value,
        )
        .withColumn("days_overdue", F.when(F.col("needs_attention"), days).otherwise(F.lit(0)))
    )


def latest_note(notes: DataFrame) -> DataFrame:
    """One row per case: the last note in the file wins (pipeline._latest_note), and a count."""
    by_case = Window.partitionBy("case_id")
    return (
        notes.withColumnRenamed("text", "note_text")
        .withColumnRenamed("source", "note_source")
        .withColumnRenamed("position", "note_position")
        .withColumn("note_count", F.count("*").over(by_case))
        .withColumn("nth", F.row_number().over(by_case.orderBy(F.col("note_position").desc())))
        .filter(F.col("nth") == 1)
        .select("case_id", "note_id", "note_text", "note_source", "note_position", "note_count")
    )


def word_count(column: str) -> F.Column:
    """len(text.split()): runs of whitespace separate words, edges do not count."""
    return F.size(F.filter(F.split(F.col(column), r"\s+"), lambda word: word != ""))


def all_flagged(
    cases: DataFrame,
    notes: DataFrame,
    shipments: DataFrame,
    *,
    as_of: date,
    min_words: int,
) -> DataFrame:
    """Every flagged case, with its latest note, its eligibility, and facts about its quality."""
    flagged = with_attention(cases, as_of).filter(F.col("needs_attention"))
    ship = shipments.select(
        "order_id",
        "shipment_status",
        F.datediff(F.lit(as_of.isoformat()).cast("date"), "last_scan_date").alias("scan_age_days"),
    )
    joined = (
        flagged.join(latest_note(notes), "case_id", "left")
        .join(ship, "order_id", "left")
        .withColumn("note_words", F.when(F.col("note_text").isNotNull(), word_count("note_text")))
    )
    short = F.lit(min_words > 0) & (F.col("note_words") < min_words)
    return (
        joined.withColumn(
            "eligibility",
            F.when(F.col("note_text").isNull(), F.lit(NO_NOTE))
            .when(short, F.lit(SHORT))
            .otherwise(F.lit(ELIGIBLE)),
        )
        .withColumn(
            "eligibility_reason",
            F.when(F.col("eligibility") == NO_NOTE, F.lit("no note is linked to this case"))
            .when(F.col("eligibility") == SHORT, F.lit(SKIPPED_SHORT))
            .otherwise(
                F.concat(
                    F.lit("note has "),
                    F.col("note_words").cast("string"),
                    F.lit(f" words; the minimum is {min_words}"),
                )
            ),
        )
        .withColumnRenamed("source", "case_source")
        .withColumnRenamed("row_number", "case_row")
    )


REVIEW_COLUMNS = [
    "case_id", "order_id", "case_source", "case_row", "note_id", "note_source", "note_position",
    "note_text", "eligibility", "eligibility_reason", "days_overdue", "note_words", "note_count",
    "shipment_status", "scan_age_days",
]  # fmt: skip


def review_candidates(flagged: DataFrame, max_candidates: int) -> DataFrame:
    """Only what the next class may send to a model: eligible rows, oldest problems first, capped.

    orderBy then limit keeps the cap deterministic: the same input always picks the same rows.
    """
    return (
        flagged.filter(F.col("eligibility") == ELIGIBLE)
        .orderBy(F.col("days_overdue").desc(), F.col("case_id"))
        .limit(max_candidates)
        .select(*REVIEW_COLUMNS)
    )
