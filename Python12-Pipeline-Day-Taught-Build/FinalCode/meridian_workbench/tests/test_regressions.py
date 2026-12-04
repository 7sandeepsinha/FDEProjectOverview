"""Regression tests: one for each failure we have really seen. Each name says what it keeps out."""

from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

import pytest

from meridian_workbench.domain import RejectCategory
from meridian_workbench.errors import MalformedRecord
from meridian_workbench.loaders import load_cases
from meridian_workbench.parsing import parse_amount, parse_date, parse_units

pytestmark = pytest.mark.regression

# Digits from other scripts: Arabic-Indic, Devanagari and full-width. Python's \d matches them all.
OTHER_SCRIPT_DIGITS = ["١٢", "१२", "１２"]


@pytest.mark.parametrize("raw", OTHER_SCRIPT_DIGITS)
def test_units_refuse_digits_from_other_scripts(raw: str) -> None:
    with pytest.raises(MalformedRecord, match="whole number"):
        parse_units(raw)


@pytest.mark.parametrize("raw", ["١٩.٩٩", "１９.９９"])
def test_amount_refuses_digits_from_other_scripts(raw: str) -> None:
    with pytest.raises(MalformedRecord, match="must look like 19.99"):
        parse_amount(raw)


def test_date_refuses_digits_from_other_scripts_with_the_right_reason() -> None:
    with pytest.raises(MalformedRecord, match="YYYY-MM-DD"):
        parse_date("٢٠٢٥-٠٣-٠٧")


def test_a_case_id_with_other_script_digits_is_quarantined(
    cases_file: Callable[..., Path],
) -> None:
    path = cases_file("C-١٢٣٤,O-6001,SHIPPED,2025-03-07", "C-1234,O-6001,SHIPPED,2025-03-07")
    rows, ledger = load_cases(path)
    assert [case.case_id for _, case in rows] == ["C-1234"]  # only the ASCII id gets in
    assert ledger.accepted == 1 and len(ledger.rejected) == 1
    assert ledger.rejected[0].category is RejectCategory.CONTRACT
    assert "case_id" in ledger.rejected[0].reason


def test_ordinary_digits_are_still_accepted() -> None:
    assert parse_units("12") == 12
    assert parse_amount("19.99") == Decimal("19.99")
    assert parse_date("2025-03-07").isoformat() == "2025-03-07"
