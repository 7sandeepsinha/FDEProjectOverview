"""Link each case to its shipment, inventory and note evidence."""

from collections.abc import Iterable, Iterator

from meridian_workbench.domain import (
    CaseContext,
    InventoryInfo,
    ShipmentInfo,
    SourceEvidence,
    SupportCase,
)


def iter_contexts(
    cases: Iterable[SupportCase],
    notes: list[SourceEvidence],
    shipments: dict[str, ShipmentInfo],
    inventory: dict[str, InventoryInfo],
) -> Iterator[CaseContext]:
    """One context at a time. The lookups are built once; the cases are never all held."""
    notes_by_case: dict[str, list[SourceEvidence]] = {}
    for note in notes:
        notes_by_case.setdefault(note.case_id, []).append(note)
    for case in cases:
        yield CaseContext(
            case=case,
            shipment=shipments.get(case.order_id),
            inventory=inventory.get(case.order_id),
            notes=tuple(notes_by_case.get(case.case_id, [])),
        )


def build_contexts(
    cases: list[SupportCase],
    notes: list[SourceEvidence],
    shipments: dict[str, ShipmentInfo],
    inventory: dict[str, InventoryInfo],
) -> list[CaseContext]:
    """The list version, for small inputs and the tests."""
    return list(iter_contexts(cases, notes, shipments, inventory))
