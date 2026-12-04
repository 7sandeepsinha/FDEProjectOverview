"""The Spark judge: the same rules and the same words as judge.py and contracts.py, in expressions.

Every check is a native column expression, so Spark can plan it and run it on the executors with
no Python in the loop. The reasons are built to read exactly like the Python ones, so that the
parity proof can compare them as text.
"""

from pyspark.sql import Column, DataFrame, Window
from pyspark.sql import functions as F

from meridian_workbench.contracts import EARLIEST_DATE, LATEST_DATE
from meridian_workbench.domain import OrderStatus, RejectCategory

STATUSES = [s.value for s in OrderStatus]
DATE_SHAPE = r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"
CASE_PATTERN = r"^C-[0-9]{4,7}$"
ORDER_PATTERN = r"^O-[0-9]{4,7}$"
RANGE_TEXT = f"must be between {EARLIEST_DATE} and {LATEST_DATE}"


def strip(name: str) -> Column:
    """Python's str.strip, including Unicode whitespace. F.trim would remove spaces only."""
    return F.regexp_replace(F.col(name), r"(?U)^[\s\x1c-\x1f]+|[\s\x1c-\x1f]+$", "")

def _empty(name: str) -> Column:
    return F.col(name).isNull() | (strip(name) == "")


def _quoted(name: str) -> Column:
    return F.concat(F.lit("'"), strip(name), F.lit("'"))


def parsed_date(name: str) -> Column:
    """A real date or null. Strict: '2025-02-30' is null, and so is '07/03/2025'."""
    return F.try_to_timestamp(strip(name), F.lit("yyyy-MM-dd")).cast("date")


def required(name: str) -> Column:
    return F.when(_empty(name), F.lit(f"{name} is empty"))


def date_reason(name: str) -> Column:
    """Empty, wrong shape, or not a calendar date: the three ways parse_date refuses."""
    return (
        F.when(_empty(name), F.lit(f"{name} is empty"))
        .when(
            ~strip(name).rlike(DATE_SHAPE),
            F.concat(F.lit(f"{name} "), _quoted(name), F.lit(" is not YYYY-MM-DD")),
        )
        .when(
            parsed_date(name).isNull(),
            F.concat(F.lit(f"{name} "), _quoted(name), F.lit(" is not a real calendar date")),
        )
    )


def status_reason(name: str) -> Column:
    allowed = ", ".join(STATUSES)
    return F.when(_empty(name), F.lit(f"{name} is empty")).when(
        ~strip(name).isin(STATUSES),
        F.concat(F.lit(f"{name} "), _quoted(name), F.lit(f" is not one of {allowed}")),
    )


def _first(*reasons: Column) -> Column:
    return F.coalesce(*reasons)


def _contract_reason(checks: list[tuple[Column, str]]) -> Column:
    """pydantic reports every failing field, in field order. We join the failures with '; '."""
    parts = F.array(*[F.when(failed, F.lit(text)) for failed, text in checks])
    joined = F.concat_ws("; ", F.filter(parts, lambda part: part.isNotNull()))
    return F.when(joined != "", joined)


def _in_range(name: str) -> Column:
    day = parsed_date(name)
    return (day >= F.lit(str(EARLIEST_DATE)).cast("date")) & (
        day <= F.lit(str(LATEST_DATE)).cast("date")
    )


def _split(df: DataFrame, source: str) -> tuple[DataFrame, DataFrame]:
    """Rows with no reason are valid; the rest become rejected rows."""
    rejected = df.filter(F.col("reason").isNotNull()).select(
        F.lit(source).alias("source"), "row_number", "category", "reason"
    )
    return df.filter(F.col("reason").isNull()), rejected


def judge_cases(df: DataFrame, source: str) -> tuple[DataFrame, DataFrame]:
    """(curated, rejected). Order of checks: unreadable, then contract, then repeats."""
    malformed = _first(
        required("case_id"),
        required("order_id"),
        status_reason("order_status"),
        date_reason("promised_date"),
    )
    contract = _contract_reason(
        [
            (~strip("case_id").rlike(CASE_PATTERN),
             f"case_id: String should match pattern '{CASE_PATTERN}'"),
            (~strip("order_id").rlike(ORDER_PATTERN),
             f"order_id: String should match pattern '{ORDER_PATTERN}'"),
            (~_in_range("promised_date"), f"promised_date: {RANGE_TEXT}"),
        ]
    )  # fmt: skip
    judged = (
        df.withColumn("m", malformed)
        .withColumn("c", F.when(F.col("m").isNull(), contract))
        .withColumn(
            "category",
            F.when(F.col("m").isNotNull(), F.lit(RejectCategory.MALFORMED.value)).when(
                F.col("c").isNotNull(), F.lit(RejectCategory.CONTRACT.value)
            ),
        )
        .withColumn("reason", F.coalesce("m", "c"))
    )
    valid, rejected = _split(judged, source)
    clean = valid.select(
        "row_number",
        strip("case_id").alias("case_id"),
        strip("order_id").alias("order_id"),
        strip("order_status").alias("order_status"),
        parsed_date("promised_date").alias("promised_date"),
    )
    by_case = Window.partitionBy("case_id").orderBy("row_number")  # this is the shuffle
    ranked = clean.withColumn("nth", F.row_number().over(by_case)).withColumn(
        "first_row", F.first("row_number").over(by_case)
    )
    repeats = ranked.filter(F.col("nth") > 1).select(
        F.lit(source).alias("source"),
        "row_number",
        F.lit(RejectCategory.DUPLICATE.value).alias("category"),
        F.concat(
            F.lit("case_id "),
            F.col("case_id"),
            F.lit(" already appears on row "),
            F.col("first_row").cast("string"),
            F.lit("; first_wins keeps that row"),
        ).alias("reason"),
    )
    curated = ranked.filter(F.col("nth") == 1).select(
        F.lit(source).alias("source"),
        "row_number", "case_id", "order_id", "order_status", "promised_date",
    )  # fmt: skip
    return curated, rejected.unionByName(repeats)


def judge_notes(df: DataFrame, source: str) -> tuple[DataFrame, DataFrame]:
    reason = _first(required("note_id"), required("case_id"), required("text"))
    judged = df.withColumn("reason", reason).withColumn(
        "category", F.when(F.col("reason").isNotNull(), F.lit(RejectCategory.MALFORMED.value))
    )
    valid, rejected = _split(judged, source)
    return (
        valid.select(
            F.lit(source).alias("source"),
            F.col("row_number").alias("position"),
            strip("note_id").alias("note_id"),
            strip("case_id").alias("case_id"),
            strip("text").alias("text"),
        ),
        rejected,
    )


def judge_shipments(df: DataFrame, source: str) -> tuple[DataFrame, DataFrame]:
    """A repeat of an order_id that was already accepted is a DUPLICATE, even if the repeat
    is itself broken: that is the order the Python judge checks in."""
    own = _first(
        required("order_id"),
        required("carrier"),
        required("shipment_status"),
        date_reason("last_scan_date"),
    )
    contract = _contract_reason([(~_in_range("last_scan_date"), f"last_scan_date: {RANGE_TEXT}")])
    judged = (
        df.withColumn("m", own)
        .withColumn("c", F.when(F.col("m").isNull(), contract))
        .withColumn("own", F.coalesce("m", "c"))
        .withColumn("oid", strip("order_id"))
    )
    by_order = Window.partitionBy("oid")
    judged = judged.withColumn(
        "first_ok", F.min(F.when(F.col("own").isNull(), F.col("row_number"))).over(by_order)
    )
    dup = F.col("oid").isNotNull() & (F.col("row_number") > F.col("first_ok")) & ~_empty("order_id")
    judged = (
        judged.withColumn(
            "reason",
            F.when(
                dup,
                F.concat(
                    F.lit("order_id "), F.col("oid"), F.lit(" already has a shipment; "),
                    F.lit("the first row is kept"),
                ),
            ).otherwise(F.col("own")),
        )
        .withColumn(
            "category",
            F.when(dup, F.lit(RejectCategory.DUPLICATE.value))
            .when(F.col("m").isNotNull(), F.lit(RejectCategory.MALFORMED.value))
            .when(F.col("c").isNotNull(), F.lit(RejectCategory.CONTRACT.value)),
        )
    )  # fmt: skip
    valid, rejected = _split(judged, source)
    return (
        valid.select(
            F.lit(source).alias("source"),
            "row_number",
            F.col("oid").alias("order_id"),
            strip("carrier").alias("carrier"),
            strip("shipment_status").alias("shipment_status"),
            parsed_date("last_scan_date").alias("last_scan_date"),
        ),
        rejected,
    )
