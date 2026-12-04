"""Defensive parsing: each parser accepts one meaning and refuses everything else with a reason."""

from decimal import Decimal

import pytest

from meridian_workbench.domain import OrderStatus
from meridian_workbench.errors import MalformedRecord
from meridian_workbench.parsing import parse_amount, parse_date, parse_status, parse_units

pytestmark = pytest.mark.unit


def test_date_accepts_the_iso_form() -> None:
    assert parse_date("2025-03-07").isoformat() == "2025-03-07"


@pytest.mark.parametrize(
    ("raw", "reason"),
    [
        ("20250307", "YYYY-MM-DD"),
        ("07/03/2025", "YYYY-MM-DD"),
        ("2025-02-30", "real calendar date"),
    ],
)
def test_date_refuses_other_forms_and_says_why(raw: str, reason: str) -> None:
    with pytest.raises(MalformedRecord, match=reason):
        parse_date(raw)


def test_amount_accepts_two_decimal_places() -> None:
    assert parse_amount("19.99") == Decimal("19.99")


@pytest.mark.parametrize("raw", ["1.250", "1,250.00", "NaN", "Infinity", "-3.00"])
def test_amount_refuses_anything_but_two_decimal_places(raw: str) -> None:
    with pytest.raises(MalformedRecord, match="must look like 19.99"):
        parse_amount(raw)


def test_units_accepts_a_whole_number() -> None:
    assert parse_units("14") == 14


@pytest.mark.parametrize(
    ("raw", "reason"),
    [("-3", "whole number"), ("1,000", "whole number"), ("2.5", "whole number"), ("", "is empty")],
)
def test_units_refuses_everything_else(raw: str, reason: str) -> None:
    with pytest.raises(MalformedRecord, match=reason):
        parse_units(raw)


def test_status_trims_spaces_but_not_case() -> None:
    assert parse_status("  SHIPPED ") is OrderStatus.SHIPPED
    with pytest.raises(MalformedRecord):
        parse_status("shipped")
