"""The application on fakes: one case, one note, one shipment, in memory. No data folder.

Run from a Class 10 tree (section 5 onward):  python scratch/s5_fake_source.py
"""

import json
from dataclasses import replace
from pathlib import Path
from tempfile import mkdtemp

from meridian_workbench.config import load_settings
from meridian_workbench.demo_model import demo_model
from meridian_workbench.memory_adapters import MemoryRecordSource, MemoryStore
from meridian_workbench.pipeline import run_batch_with
from meridian_workbench.ports import SourceSet

sources = SourceSet(
    cases=MemoryRecordSource(
        "cases.csv",
        [
            {
                "case_id": "C-1001",
                "order_id": "O-5001",
                "order_status": "SHIPPED",
                "promised_date": "2025-03-01",
            }
        ],
        first_position=2,
    ),
    notes=MemoryRecordSource(
        "notes.json",
        [
            {
                "note_id": "N-01",
                "case_id": "C-1001",
                "text": "Held at depot awaiting address confirmation",
            }
        ],
    ),
    shipments=MemoryRecordSource(
        "shipments.csv",
        [
            {
                "order_id": "O-5001",
                "carrier": "NorthPost",
                "shipment_status": "HELD",
                "last_scan_date": "2025-03-09",
            }
        ],
        first_position=2,
    ),
    inventory=MemoryRecordSource(
        "inventory.csv",
        [
            {
                "order_id": "O-5001",
                "sku": "SKU-100",
                "units_on_hand": "4",
                "unit_value": "9.50",
            }
        ],
        first_position=2,
    ),
    where="memory",
)
out = Path(mkdtemp()) / "outputs"
settings = replace(
    load_settings(),
    output_dir=out,
    ai_mode="live",
    api_key="demo-key",
    min_note_words=0,
)
store = MemoryStore()
summary = run_batch_with(sources, lambda batch_id: store, settings, demo_model)

print("sources live in:", sources.where)
print("flagged:", [f["case_id"] for f in summary["flagged"]])
suggestion = store.results[0]["suggestion"]
print("suggestion:", suggestion["status"], suggestion["issue_family"])
print("store.results rows:", len(store.results))
print("documents kept:", sorted(store.documents))
print(
    "batch folders written under outputs/:",
    sorted(p.name for p in (out / "batches").glob("*")),
)
print("json round-trip ok:", json.loads(json.dumps(store.results)) == store.results)
