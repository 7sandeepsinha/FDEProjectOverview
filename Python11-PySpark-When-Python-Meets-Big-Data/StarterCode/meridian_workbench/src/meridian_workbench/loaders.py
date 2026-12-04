"""Read each source file row by row. Every row is accepted, or quarantined with a reason.

Since Class 10 the judging lives in judge.py, and the reading lives in file_adapters.py. This
file keeps the names older code and tests use: each function takes a PATH, builds the matching
file adapter, and hands it to the judge. New code that has no file should call judge.py directly.
"""

from collections.abc import Iterator
from pathlib import Path

from meridian_workbench import judge
from meridian_workbench.domain import (
    InventoryInfo,
    Ledger,
    ShipmentInfo,
    SourceEvidence,
    SupportCase,
)
from meridian_workbench.file_adapters import CsvFileSource, JsonListFileSource
from meridian_workbench.judge import flat

__all__ = [
    "flat",
    "iter_cases",
    "iter_csv_rows",
    "load_cases",
    "load_inventory",
    "load_notes",
    "load_shipments",
    "read_csv_rows",
]


def iter_csv_rows(path: Path) -> Iterator[tuple[int, dict[str, str | None]]]:
    """Each row with its line number, one at a time. Line 1 is the header, so data starts at 2."""
    return CsvFileSource(path).records()


def read_csv_rows(path: Path) -> list[tuple[int, dict[str, str | None]]]:
    """The same rows, all at once. Kept for small files and for the tests."""
    return list(iter_csv_rows(path))


def iter_cases(path: Path, ledger: Ledger) -> Iterator[tuple[int, SupportCase]]:
    return judge.iter_cases(CsvFileSource(path), ledger)


def load_cases(path: Path) -> tuple[list[tuple[int, SupportCase]], Ledger]:
    return judge.load_cases(CsvFileSource(path))


def load_notes(path: Path) -> tuple[list[SourceEvidence], Ledger]:
    return judge.load_notes(JsonListFileSource(path))


def load_shipments(path: Path) -> tuple[dict[str, ShipmentInfo], Ledger]:
    return judge.load_shipments(CsvFileSource(path))


def load_inventory(path: Path) -> tuple[dict[str, InventoryInfo], Ledger]:
    return judge.load_inventory(CsvFileSource(path))
