"""Judge each raw record from a source: accept it as a typed record, or quarantine it with a reason.

This is the part of loading that is business logic. Where the records come from is not its
concern: it asks a RecordSource (ports.py) and never opens a file. loaders.py offers the same
functions for a path, built on the file adapters.
"""

import json
from collections.abc import Iterator
from dataclasses import fields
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
from meridian_workbench.errors import ContractViolation, MalformedRecord
from meridian_workbench.parsing import (
    parse_amount,
    parse_date,
    parse_status,
    parse_units,
    require_text,
)
from meridian_workbench.ports import RecordSource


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


def iter_cases(source: RecordSource, ledger: Ledger) -> Iterator[tuple[int, SupportCase]]:
    """Yield each good case with its position. Bad rows go to the ledger as they are met.

    The ledger is complete only after the loop has run to the end.
    """
    for row_number, row in source.records():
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


def load_cases(source: RecordSource) -> tuple[list[tuple[int, SupportCase]], Ledger]:
    ledger = Ledger(source.name)
    rows = list(iter_cases(source, ledger))
    ledger.accepted = len(rows)
    return rows, ledger


def load_notes(source: RecordSource) -> tuple[list[SourceEvidence], Ledger]:
    """A note source has no line numbers, so the position is the item's place (1 is first)."""
    ledger = Ledger(source.name)
    notes: list[SourceEvidence] = []
    for position, item in source.records():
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


def load_shipments(source: RecordSource) -> tuple[dict[str, ShipmentInfo], Ledger]:
    ledger = Ledger(source.name)
    shipments: dict[str, ShipmentInfo] = {}
    for row_number, row in source.records():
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


def load_inventory(source: RecordSource) -> tuple[dict[str, InventoryInfo], Ledger]:
    ledger = Ledger(source.name)
    inventory: dict[str, InventoryInfo] = {}
    for row_number, row in source.records():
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
