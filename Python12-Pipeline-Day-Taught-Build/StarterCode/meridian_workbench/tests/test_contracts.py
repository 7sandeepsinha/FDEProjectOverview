"""Data contracts: patterns, ranges, strict versus lax, and the shape of a model reply."""

import json
from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from meridian_workbench.config import load_settings
from meridian_workbench.contracts import (
    CaseContract,
    InventoryContract,
    SuggestionContract,
    describe_errors,
    freshness,
    validate_record,
)
from meridian_workbench.domain import OrderStatus, RejectCategory, SourceEvidence
from meridian_workbench.errors import ContractViolation
from meridian_workbench.loaders import load_cases

pytestmark = pytest.mark.contract

NOTE = SourceEvidence("N-01", "C-1002", "Held at depot awaiting address confirmation")
GOOD = {
    "issue_family": "ADDRESS_CONFIRMATION",
    "summary": "Held until the address is confirmed.",
    "evidence_span": "awaiting address confirmation",
    "source_note_id": "N-01",
    "review_required": False,
}


def reply(**changes: object) -> str:
    return json.dumps({**GOOD, **changes})


def test_a_good_case_passes_the_contract() -> None:
    case = validate_record(
        CaseContract,
        {
            "case_id": "C-1001",
            "order_id": "O-5001",
            "order_status": OrderStatus.SHIPPED,
            "promised_date": date(2025, 3, 7),
        },
    )
    assert case.case_id == "C-1001"


def test_pattern_and_range_failures_are_contract_violations() -> None:
    base = {"order_id": "O-5001", "order_status": OrderStatus.SHIPPED}
    with pytest.raises(ContractViolation, match="case_id"):
        validate_record(
            CaseContract, {**base, "case_id": "C-12", "promised_date": date(2025, 3, 7)}
        )
    with pytest.raises(ContractViolation, match="must be between"):
        validate_record(
            CaseContract, {**base, "case_id": "C-1001", "promised_date": date(1999, 1, 1)}
        )


def test_lax_mode_coerces_and_strict_mode_refuses() -> None:
    data = {"sku": "SKU-101", "units_on_hand": "12", "unit_value": "1.50"}
    lax = InventoryContract.model_validate(data)
    assert lax.units_on_hand == 12 and lax.unit_value == Decimal("1.50")  # text became numbers
    with pytest.raises(ValidationError):
        InventoryContract.model_validate(data, strict=True)  # text is not a number here


def test_negative_stock_and_unknown_fields_are_refused() -> None:
    good = {"sku": "SKU-101", "units_on_hand": 3, "unit_value": Decimal("1.50")}
    with pytest.raises(ContractViolation, match="units_on_hand"):
        validate_record(InventoryContract, {**good, "units_on_hand": -1})
    with pytest.raises(ContractViolation, match="color"):
        validate_record(InventoryContract, {**good, "color": "red"})


def test_loader_quarantines_contract_failures_with_their_own_category() -> None:
    rows, ledger = load_cases(load_settings().fixtures_dir / "cases_contract_failures.csv")
    assert [case.case_id for _, case in rows] == ["C-4001", "C-4005", "C-4006"]
    categories = [(r.row_number, r.category) for r in ledger.rejected]
    assert categories == [
        (3, RejectCategory.CONTRACT),
        (4, RejectCategory.CONTRACT),
        (5, RejectCategory.MALFORMED),
    ]
    assert ledger.input_rows == ledger.accepted + len(ledger.rejected)


def test_good_reply_passes_with_the_note_as_context() -> None:
    parsed = SuggestionContract.model_validate_json(reply(), strict=True, context={"note": NOTE})
    assert parsed.issue_family is not None


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"evidence_span": "made up quote"}, "does not appear in the note"),
        ({"source_note_id": "N-09"}, "source_note_id must be N-01"),
        ({"issue_family": "WEATHER"}, "issue_family"),
        ({"review_required": "no"}, "review_required"),
        ({"color": "red"}, "color"),
    ],
)
def test_bad_replies_are_refused_with_a_clear_reason(
    changes: dict[str, object], expected: str
) -> None:
    with pytest.raises(ValidationError) as caught:
        SuggestionContract.model_validate_json(
            reply(**changes), strict=True, context={"note": NOTE}
        )
    assert expected in describe_errors(caught.value)


def test_an_abstention_may_not_carry_a_quote() -> None:
    bad = reply(issue_family=None, summary=None, evidence_span="awaiting", review_required=True)
    with pytest.raises(ValidationError, match="abstention"):
        SuggestionContract.model_validate_json(bad, strict=True, context={"note": NOTE})


def test_freshness_flags_an_old_file() -> None:
    assert freshness(date(2025, 3, 9), date(2025, 3, 10), 14)["status"] == "FRESH"
    assert freshness(date(2025, 2, 1), date(2025, 3, 10), 14)["status"] == "STALE"
    assert freshness(None, date(2025, 3, 10), 14)["status"] == "NO_DATA"


def test_a_missing_note_is_an_error_not_a_pass() -> None:
    with pytest.raises(TypeError):
        SuggestionContract.model_validate_json(reply(), strict=True)


def test_a_very_short_quote_is_refused() -> None:
    with pytest.raises(ValidationError, match="at least 10 characters"):
        SuggestionContract.model_validate_json(
            reply(evidence_span="at"), strict=True, context={"note": NOTE}
        )


def test_abstained_true_cannot_come_with_an_issue_family() -> None:
    with pytest.raises(ValidationError, match="abstained is true"):
        SuggestionContract.model_validate_json(
            reply(abstained=True), strict=True, context={"note": NOTE}
        )


@pytest.mark.regression
@pytest.mark.parametrize(
    ("case_id", "order_id", "ok"),
    [
        ("C-1002", "O-5002", True),  # four digits: the width the sample data always had
        ("C-20999", "O-25999", True),  # five digits: a 20,000-row export needs this
        ("C-10000000", "O-50000000", False),  # eight digits is wider than any export we expect
        ("C-100", "O-500", False),  # three digits is too short
    ],
)
def test_id_width_allows_four_to_seven_digits(case_id: str, order_id: str, ok: bool) -> None:
    """Before Class 8 the patterns held exactly four digits, so a big export was quarantined."""
    record = {
        "case_id": case_id,
        "order_id": order_id,
        "order_status": OrderStatus.SHIPPED,
        "promised_date": date(2025, 3, 7),
    }
    if ok:
        assert validate_record(CaseContract, record).case_id == case_id
    else:
        with pytest.raises(ContractViolation):
            validate_record(CaseContract, record)
