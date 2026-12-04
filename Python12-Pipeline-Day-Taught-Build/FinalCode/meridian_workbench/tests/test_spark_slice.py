"""The Spark slice must agree with the Python code of Classes 1 to 10, on clean and on dirty data.

The Python side is trusted; it is not changed. These checks run the slice into a temporary folder,
read the Parquet back with pyarrow, and compare. One session is shared (conftest.py: spark).
"""

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pytest
from pyspark.sql import SparkSession
from pyspark.sql import functions as F

from meridian_workbench.domain import Ledger
from meridian_workbench.legacy import map_legacy_status
from meridian_workbench.reconcile import check_quality
from meridian_workbench.spark.candidates import word_count
from meridian_workbench.spark.parity import Check, read_table, run_parity
from meridian_workbench.spark.readers import legacy_status_expression, read_cases_csv
from meridian_workbench.spark.schemas import CASES_SCHEMA
from meridian_workbench.spark.vertical_slice import quality_gate, run_slice

pytestmark = pytest.mark.spark

ROOT = Path(__file__).resolve().parents[1]
AS_OF = date(2025, 3, 10)
CHECKS = ["counts", "identifiers", "mappings", "rejection reasons", "review candidates"]


@dataclass(frozen=True)
class Scenario:
    data: Path
    history: Path | None
    out: Path
    checks: dict[str, Check]


def _run(
    spark: SparkSession, data: Path, history: Path | None, out: Path, cap: int = 200
) -> Scenario:
    run_slice(
        spark, data, history, out, as_of=AS_OF, min_words=3, max_candidates=cap,
        model="claude-haiku-5-5", prompt_version="v2", max_output_tokens=300,
        max_quarantine_share=1.0,
    )  # fmt: skip
    checks = run_parity(data, history, out, as_of=AS_OF, min_words=3, cap=cap)
    return Scenario(data, history, out, {c.name: c for c in checks})


@pytest.fixture(scope="module")
def clean(spark: SparkSession, tmp_path_factory: pytest.TempPathFactory) -> Scenario:
    return _run(
        spark,
        ROOT / "data",
        ROOT / "history" / "cases_2024.parquet",
        tmp_path_factory.mktemp("clean"),
    )


@pytest.fixture(scope="module")
def dirty(spark: SparkSession, tmp_path_factory: pytest.TempPathFactory) -> Scenario:
    return _run(spark, ROOT / "fixtures" / "spark_dirty", None, tmp_path_factory.mktemp("dirty"))


@pytest.mark.parametrize("name", CHECKS)
def test_parity_on_the_sample_and_the_history_file(clean: Scenario, name: str) -> None:
    assert clean.checks[name].differences == []
    assert clean.checks[name].size > 0


@pytest.mark.parametrize("name", CHECKS)
def test_parity_on_the_dirty_fixture(dirty: Scenario, name: str) -> None:
    assert dirty.checks[name].differences == []
    assert dirty.checks[name].size > 0


def test_the_sample_run_flags_the_same_four_cases_as_the_python_run(clean: Scenario) -> None:
    manifest = json.loads((clean.out / "manifest.json").read_text(encoding="utf-8"))
    assert (manifest["flagged"], manifest["eligible"]) == (4, 2)
    assert (manifest["skipped_short"], manifest["no_note"]) == (1, 1)
    flagged = [r["case_id"] for r in read_table(clean.out / "review_candidates")]
    assert flagged == ["C-1002", "C-1006"]


def test_no_model_call_is_made_and_none_is_recorded(clean: Scenario) -> None:
    manifest = json.loads((clean.out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["model_calls_made"] == 0
    assert manifest["estimate"]["candidates"] == manifest["written"]


def test_the_cap_keeps_the_oldest_problems_and_says_what_it_left_out(
    spark: SparkSession, tmp_path: Path
) -> None:
    capped = _run(spark, ROOT / "fixtures" / "spark_dirty", None, tmp_path, cap=1)
    rows = read_table(capped.out / "review_candidates")
    manifest = json.loads((capped.out / "manifest.json").read_text(encoding="utf-8"))
    assert [r["case_id"] for r in rows] == ["C-3015"]  # nine days overdue: the oldest problem
    assert manifest["left_out_by_cap"] == manifest["eligible"] - 1 > 0
    assert capped.checks["review candidates"].differences == []


def test_the_history_file_loses_its_internal_columns(clean: Scenario) -> None:
    assert set(read_table(clean.out / "curated" / "cases")[0]) == {
        "source", "row_number", "case_id", "order_id", "order_status", "promised_date",
        "attention_reason", "needs_attention", "days_overdue",
    }  # fmt: skip


def test_a_csv_row_number_is_its_line_number(spark: SparkSession) -> None:
    rows = read_cases_csv(spark, ROOT / "data" / "cases.csv").orderBy("row_number").collect()
    assert [r["row_number"] for r in rows] == [2, 3, 4, 5, 6, 7, 8]
    assert rows[0]["case_id"] == "C-1001"


@pytest.mark.parametrize(
    "code",
    [
        None,
        "",
        "  ",
        " done",
        "SENT",
        "open ",
        "Void",
        "LOST",
        "dOnE ",
        "\tdone",
        "\u00a0done\u00a0",
    ],
)
def test_the_status_mapping_is_the_python_mapping(spark: SparkSession, code: str | None) -> None:
    frame = spark.createDataFrame([(code,)], "statusCode string")
    got = frame.select(legacy_status_expression("statusCode").alias("s")).first()
    assert got is not None
    assert got["s"] == map_legacy_status(code)


@pytest.mark.parametrize(
    "text", ["see previous", "a", "  a  b ", "box\tcrushed  on arrival", "one two three"]
)
def test_the_word_count_is_len_of_split(spark: SparkSession, text: str) -> None:
    frame = spark.createDataFrame([(text,)], "note string")
    got = frame.select(word_count("note").alias("n")).first()
    assert got is not None
    assert got["n"] == len(text.split())


def test_an_explicit_schema_keeps_every_column_text(spark: SparkSession) -> None:
    inferred = spark.read.csv(str(ROOT / "data" / "cases.csv"), header=True, inferSchema=True)
    explicit = spark.read.csv(str(ROOT / "data" / "cases.csv"), header=True, schema=CASES_SCHEMA)
    assert dict(inferred.dtypes)["promised_date"] == "date"
    assert set(dict(explicit.dtypes).values()) == {"string"}


def test_strict_date_parsing_raises_and_try_parsing_returns_null(spark: SparkSession) -> None:
    frame = spark.createDataFrame([("2025-02-30",)], "d string")
    safe = frame.select(
        F.try_to_timestamp("d", F.lit("yyyy-MM-dd")).cast("date").alias("x")
    ).first()
    assert safe is not None
    assert safe["x"] is None
    with pytest.raises(Exception, match="CANNOT_PARSE_TIMESTAMP"):
        frame.select(F.to_date("d", "yyyy-MM-dd")).collect()


@pytest.mark.parametrize(("input_rows", "quarantined"), [(16, 10), (20, 2), (0, 0)])
def test_the_spark_gate_says_what_the_python_gate_says(input_rows: int, quarantined: int) -> None:
    ledger = Ledger("cases.csv", input_rows=input_rows, accepted=input_rows - quarantined)
    for number in range(quarantined):
        ledger.reject(number, "MALFORMED", "", "x")  # type: ignore[arg-type]
    counts = [
        {
            "source": "cases.csv",
            "input": input_rows,
            "accepted": ledger.accepted,
            "quarantined": quarantined,
        }
    ]  # noqa: E501
    expected: str | None
    try:
        check_quality(ledger, 0.05)
        expected = None
    except Exception as error:
        expected = str(error)
    try:
        quality_gate(counts, 0.05)
        got = None
    except Exception as error:
        got = str(error)
    assert got == expected
