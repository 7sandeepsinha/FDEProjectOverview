"""Read each source file row by row. Every row is accepted, or quarantined with a reason."""

import json
from collections.abc import Iterator
from dataclasses import fields
from pathlib import Path
from typing import Any

from meridian_workbench.contracts import (
    CaseContract,
    InventoryContract,
    ShipmentContract,
    validate_record,
)
from meridian_workbench.domain import (
    InventoryInfo,
    Ledger,
    RejectCategory,
    ShipmentInfo,
    SourceEvidence,
    SupportCase,
)
from meridian_workbench.errors import ContractViolation, MalformedRecord, UnreadableSource
from meridian_workbench.fileio import iter_csv_dicts, read_json
from meridian_workbench.parsing import (
    parse_amount,
    parse_date,
    parse_status,
    parse_units,
    require_text,
)


def flat(record: Any) -> dict[str, Any]:
    """A flat dataclass as a dict.

    dataclasses.asdict also copies every value, which is slow here and not needed: dates, text,
    numbers and enums cannot be changed after they are made.
    """
    return {f.name: getattr(record, f.name) for f in fields(record)}


def _category(problem: Exception) -> RejectCategory:
    """A contract failure is a different kind of problem from text we could not read."""
    return (
        RejectCategory.CONTRACT
        if isinstance(problem, ContractViolation)
        else RejectCategory.MALFORMED
    )


def iter_csv_rows(path: Path) -> Iterator[tuple[int, dict[str, str | None]]]:
    """Each row with its line number, one at a time. Line 1 is the header, so data starts at 2."""
    return enumerate(iter_csv_dicts(path), start=2)


def read_csv_rows(path: Path) -> list[tuple[int, dict[str, str | None]]]:
    """The same rows, all at once. Kept for small files and for the tests."""
    return list(iter_csv_rows(path))


def iter_cases(path: Path, ledger: Ledger) -> Iterator[tuple[int, SupportCase]]:
    """Yield each good case with its line number. Bad rows go to the ledger as they are met.

    The ledger is complete only after the loop has run to the end.
    """
    for row_number, row in iter_csv_rows(path):
        ledger.input_rows += 1
        try:
            case = SupportCase(
                case_id=require_text(row.get("case_id"), "case_id"),
                order_id=require_text(row.get("order_id"), "order_id"),
                order_status=parse_status(row.get("order_status")),
                promised_date=parse_date(row.get("promised_date")),
            )
            validate_record(CaseContract, flat(case))
        except (MalformedRecord, ContractViolation) as problem:
            ledger.reject(row_number, _category(problem), str(dict(row)), str(problem))
            continue
        yield row_number, case


def load_cases(path: Path) -> tuple[list[tuple[int, SupportCase]], Ledger]:
    ledger = Ledger(path.name)
    rows = list(iter_cases(path, ledger))
    ledger.accepted = len(rows)
    return rows, ledger


def load_notes(path: Path) -> tuple[list[SourceEvidence], Ledger]:
    """notes.json has no line numbers, so the row number is the item's position (1 is first)."""
    ledger = Ledger(path.name)
    notes: list[SourceEvidence] = []
    try:
        items = read_json(path)
    except json.JSONDecodeError as error:
        raise UnreadableSource(f"{path.name} is not valid JSON: {error}") from error
    if not isinstance(items, list):
        raise UnreadableSource(f"{path.name} must hold a list of notes")
    for position, item in enumerate(items, start=1):
        ledger.input_rows += 1
        try:
            if not isinstance(item, dict):
                raise MalformedRecord("the note is not an object with fields")
            note = SourceEvidence(
                note_id=require_text(item.get("note_id"), "note_id"),
                case_id=require_text(item.get("case_id"), "case_id"),
                text=require_text(item.get("text"), "text"),
            )
        except MalformedRecord as problem:
            ledger.reject(position, RejectCategory.MALFORMED, json.dumps(item), str(problem))
            continue
        notes.append(note)
    ledger.accepted = len(notes)
    return notes, ledger


def load_shipments(path: Path) -> tuple[dict[str, ShipmentInfo], Ledger]:
    ledger = Ledger(path.name)
    shipments: dict[str, ShipmentInfo] = {}
    for row_number, row in iter_csv_rows(path):
        ledger.input_rows += 1
        try:
            order_id = require_text(row.get("order_id"), "order_id")
            if order_id in shipments:
                ledger.reject(
                    row_number,
                    RejectCategory.DUPLICATE,
                    str(dict(row)),
                    f"order_id {order_id} already has a shipment; the first row is kept",
                )
                continue
            info = ShipmentInfo(
                carrier=require_text(row.get("carrier"), "carrier"),
                shipment_status=require_text(row.get("shipment_status"), "shipment_status"),
                last_scan_date=parse_date(row.get("last_scan_date"), "last_scan_date"),
            )
            validate_record(ShipmentContract, flat(info))
            shipments[order_id] = info
        except (MalformedRecord, ContractViolation) as problem:
            ledger.reject(row_number, _category(problem), str(dict(row)), str(problem))
    ledger.accepted = len(shipments)
    return shipments, ledger


def load_inventory(path: Path) -> tuple[dict[str, InventoryInfo], Ledger]:
    ledger = Ledger(path.name)
    inventory: dict[str, InventoryInfo] = {}
    for row_number, row in iter_csv_rows(path):
        ledger.input_rows += 1
        try:
            order_id = require_text(row.get("order_id"), "order_id")
            if order_id in inventory:
                ledger.reject(
                    row_number,
                    RejectCategory.DUPLICATE,
                    str(dict(row)),
                    f"order_id {order_id} already has an inventory line; the first row is kept",
                )
                continue
            line = InventoryInfo(
                sku=require_text(row.get("sku"), "sku"),
                units_on_hand=parse_units(row.get("units_on_hand")),
                unit_value=parse_amount(row.get("unit_value")),
            )
            validate_record(InventoryContract, flat(line))
            inventory[order_id] = line
        except (MalformedRecord, ContractViolation) as problem:
            ledger.reject(row_number, _category(problem), str(dict(row)), str(problem))
    ledger.accepted = len(inventory)
    return inventory, ledger
