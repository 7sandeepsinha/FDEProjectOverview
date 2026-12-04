"""How long does the Python judge take on a big export? Cases, notes and shipments, one by one.

Usage: python scratch/s1_python_baseline.py scratch/export
Only the Class 10 code runs here. It is the trusted side, and the clock for the Spark side.
"""

import sys
import time
from pathlib import Path

from meridian_workbench.domain import Ledger
from meridian_workbench.file_adapters import CsvFileSource, JsonListFileSource
from meridian_workbench.judge import iter_cases, load_notes, load_shipments
from meridian_workbench.reconcile import iter_unique_cases

folder = Path(sys.argv[1])
start = time.perf_counter()
cases_ledger = Ledger("cases.csv")
rows = iter_cases(CsvFileSource(folder / "cases.csv"), cases_ledger)
kept = sum(1 for _ in iter_unique_cases(rows, cases_ledger, "first_wins"))
print(f"cases.csv: input {cases_ledger.input_rows}, accepted {kept}, "
      f"quarantined {len(cases_ledger.rejected)}")  # fmt: skip
_, notes_ledger = load_notes(JsonListFileSource(folder / "notes.json"))
print(f"notes.json: input {notes_ledger.input_rows}, accepted {notes_ledger.accepted}")
_, ships_ledger = load_shipments(CsvFileSource(folder / "shipments.csv"))
print(f"shipments.csv: input {ships_ledger.input_rows}, accepted {ships_ledger.accepted}")
print(f"python judge, three sources: {time.perf_counter() - start:.1f} seconds")
