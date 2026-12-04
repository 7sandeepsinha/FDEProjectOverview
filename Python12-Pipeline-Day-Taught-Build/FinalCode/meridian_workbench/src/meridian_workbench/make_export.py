"""Write a large, repeatable export for measuring: python -m meridian_workbench.make_export.

The rows follow a fixed pattern, so the same --rows always gives the same files. About one row in
ninety-seven is broken on purpose, so the quarantine path is exercised without tripping the gate.
"""

import argparse
import csv
import json
from pathlib import Path

STATUSES = ["DELIVERED", "SHIPPED", "SHIPPED", "CANCELLED", "PROCESSING", "SHIPPED", "PROCESSING"]
SHIPMENT_STATUSES = ["IN_TRANSIT", "HELD_AT_DEPOT", "DELIVERED", "IN_TRANSIT"]
NOTES = [
    "Held at depot awaiting address confirmation",
    "Carrier reports a delay at the sorting hub",
    "Parcel arrived damaged and the box was crushed",
    "Customer was not home, card left at the door",
    "Out of stock until next week",
    "see previous",
    "cust n/a x2, rtn to dpt",
]


def case_id(i: int) -> str:
    return f"C-{1000 + i}"


def order_id(i: int) -> str:
    return f"O-{5000 + i}"


def write_export(out_dir: Path, rows: int) -> None:
    """Four files in out_dir: cases.csv, shipments.csv, inventory.csv and notes.json."""
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_dir / "cases.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["case_id", "order_id", "order_status", "promised_date"])
        for i in range(rows):
            promised = f"2025-03-{11 + i % 18:02d}"  # on time: after the batch date
            if i % 9 == 0:
                promised = f"2025-03-{1 + i % 8:02d}"  # one case in nine is overdue
            if i % 97 == 96:
                promised = "2025-13-45"  # a date that does not exist
            writer.writerow([case_id(i), order_id(i), STATUSES[i % len(STATUSES)], promised])
    with open(out_dir / "shipments.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["order_id", "carrier", "shipment_status", "last_scan_date"])
        for i in range(rows):
            scan = f"2025-03-{1 + i % 9:02d}"
            writer.writerow([order_id(i), f"CARRIER_{'AB'[i % 2]}", SHIPMENT_STATUSES[i % 4], scan])
    with open(out_dir / "inventory.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["order_id", "sku", "units_on_hand", "unit_value"])
        for i in range(rows):
            writer.writerow([order_id(i), f"SKU-{100 + i % 50}", i % 40, f"{10 + i % 90}.99"])
    notes = [
        {"note_id": f"N-{i}", "case_id": case_id(i), "text": NOTES[(i // 3) % len(NOTES)]}
        for i in range(0, rows, 3)  # one note for every third case
    ]
    (out_dir / "notes.json").write_text(json.dumps(notes), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Write a large export for measuring.")
    parser.add_argument("--rows", type=int, default=50_000, help="cases to write")
    parser.add_argument("--out", type=Path, default=Path("scratch/export"), help="folder to write")
    args = parser.parse_args()
    write_export(args.out, args.rows)
    notes = len(range(0, args.rows, 3))
    print(f"wrote {args.rows} cases, shipments, inventory lines and {notes} notes to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
