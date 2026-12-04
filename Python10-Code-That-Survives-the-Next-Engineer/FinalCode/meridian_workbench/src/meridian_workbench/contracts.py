"""Data contracts: the rules for a record, written once as models.

A contract answers one question: is this record allowed into the Workbench? The text readers in
parsing.py turn raw text into typed values. A contract then checks the typed values, strictly.
"""

import re
from datetime import date
from decimal import Decimal
from typing import Any, TypeVar

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    ValidationInfo,
    field_validator,
    model_validator,
)

from meridian_workbench.domain import IssueFamily, OrderStatus, SourceEvidence
from meridian_workbench.errors import ContractViolation

EARLIEST_DATE = date(2020, 1, 1)
LATEST_DATE = date(2035, 12, 31)
NOT_JSON = "the reply was not valid JSON"
MIN_QUOTE_CHARS = 10


def _in_range(value: date) -> date:
    if not EARLIEST_DATE <= value <= LATEST_DATE:
        raise ValueError(f"must be between {EARLIEST_DATE} and {LATEST_DATE}")
    return value


class _Contract(BaseModel):
    """Frozen, and no unknown fields: a surprise field is an error, not a silent extra."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class CaseContract(_Contract):
    case_id: str = Field(pattern=r"^C-[0-9]{4,7}$")
    order_id: str = Field(pattern=r"^O-[0-9]{4,7}$")
    order_status: OrderStatus
    promised_date: date

    @field_validator("promised_date")
    @classmethod
    def promised_in_range(cls, value: date) -> date:
        return _in_range(value)


class ShipmentContract(_Contract):
    carrier: str = Field(min_length=1)
    shipment_status: str = Field(min_length=1)
    last_scan_date: date

    @field_validator("last_scan_date")
    @classmethod
    def scan_in_range(cls, value: date) -> date:
        return _in_range(value)


class InventoryContract(_Contract):
    sku: str = Field(pattern=r"^SKU-[0-9]{3}$")
    units_on_hand: int = Field(ge=0, le=100_000)
    unit_value: Decimal = Field(ge=0, max_digits=9, decimal_places=2)


class SuggestionContract(_Contract):
    """The shape of a model reply. Validate it with the note passed as context."""

    issue_family: IssueFamily | None
    summary: str | None
    evidence_span: str | None
    source_note_id: str = Field(min_length=1)
    review_required: bool
    abstained: bool = False
    abstain_reason: str | None = None

    @model_validator(mode="after")
    def check_reply(self, info: ValidationInfo) -> "SuggestionContract":
        note = (info.context or {}).get("note")
        if not isinstance(note, SourceEvidence):
            raise TypeError("SuggestionContract needs context={'note': <SourceEvidence>}")
        if self.source_note_id != note.note_id:
            raise ValueError(f"source_note_id must be {note.note_id}, not {self.source_note_id}")
        if self.abstained and self.issue_family is not None:
            raise ValueError("abstained is true, so issue_family must be empty")
        if self.issue_family is None:
            if self.summary is not None or self.evidence_span is not None:
                raise ValueError("an abstention must not carry a summary or an evidence_span")
            if not self.review_required:
                raise ValueError("an abstention must set review_required to true")
            return self
        if not self.summary or not self.summary.strip():
            raise ValueError("summary is required when issue_family is set")
        if not self.evidence_span:
            raise ValueError("evidence_span is required when issue_family is set")
        if len(self.evidence_span) < MIN_QUOTE_CHARS:
            raise ValueError(f"evidence_span must be at least {MIN_QUOTE_CHARS} characters")
        if self.evidence_span not in note.text:
            raise ValueError("evidence_span does not appear in the note")
        return self


def describe_errors(error: ValidationError) -> str:
    """One short sentence for the quarantine file or the log. The first three problems only."""
    problems = error.errors()
    if any(item["type"] == "json_invalid" for item in problems):
        return NOT_JSON
    parts = []
    for item in problems[:3]:
        place = ".".join(str(p) for p in item["loc"]) or "reply"
        message = re.sub(r"^Value error, ", "", item["msg"])
        parts.append(f"{place}: {message}")
    return "; ".join(parts)


ContractT = TypeVar("ContractT", bound=BaseModel)


def validate_record(contract: type[ContractT], data: dict[str, Any]) -> ContractT:
    """Strict validation of an already typed record. A failure becomes a ContractViolation."""
    try:
        return contract.model_validate(data, strict=True)
    except ValidationError as error:
        raise ContractViolation(describe_errors(error)) from error


def freshness(newest: date | None, batch_date: date, max_age_days: int) -> dict[str, Any]:
    """How old is the newest shipment scan? An old file is flagged, never silently trusted."""
    if newest is None:
        return {
            "newest_scan": None,
            "age_days": None,
            "limit_days": max_age_days,
            "status": "NO_DATA",
        }
    age = (batch_date - newest).days
    status = "FRESH" if 0 <= age <= max_age_days else "STALE"
    return {
        "newest_scan": newest.isoformat(),
        "age_days": age,
        "limit_days": max_age_days,
        "status": status,
    }
