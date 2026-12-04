"""A RecordSource written in ten lines, in this file. The judge accepts it as it is.

Run from a Class 10 tree (section 3 onward):  python scratch/s3_inline_source.py
"""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

from meridian_workbench.file_adapters import CsvFileSource
from meridian_workbench.judge import load_cases
from meridian_workbench.ports import RecordSource


class ThreeRows:
    name = "cases.csv"

    def exists(self) -> bool:
        return True

    def records(self) -> Iterator[tuple[int, Any]]:
        good = {"case_id": "C-1001", "order_id": "O-5001", "order_status": "SHIPPED"}
        rows = [
            {**good, "promised_date": "2025-03-01"},
            {**good, "case_id": "C-1002", "promised_date": "not-a-date"},
            {**good, "case_id": "C-1003", "order_status": "LOST", "promised_date": "2025-03-02"},
        ]
        return enumerate(rows, start=2)

    def identity(self) -> bytes:
        return b"three rows"


def show(source: RecordSource) -> None:
    cases, ledger = load_cases(source)
    print(
        f"{source.name} via {type(source).__name__}: input {ledger.input_rows}, "
        f"accepted {ledger.accepted}, quarantined {len(ledger.rejected)}"
    )
    for rejected in ledger.rejected:
        print(f"    row {rejected.row_number}: {rejected.category} - {rejected.reason}")


show(CsvFileSource(Path("data/cases.csv")))
show(ThreeRows())
