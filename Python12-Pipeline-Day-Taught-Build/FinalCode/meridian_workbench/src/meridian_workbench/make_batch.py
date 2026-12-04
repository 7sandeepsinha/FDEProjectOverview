"""Write the Class 12 batch: python -m meridian_workbench.make_batch --out fixtures/batch_b12

A fixed pattern, so the same --cases always gives the same four files. It is a small version of
what a real weekly export looks like, with every kind of trouble this class has to handle:
bad rows, a repeated case, a case that also sits in the history file, cases with several notes,
notes for cases that do not exist, orders with no shipment, repeated shipments and old scans.
Nothing here is random. Every defect comes from a modulo, so you can count it by hand.
"""

import argparse
import csv
import json
from datetime import date, timedelta
from pathlib import Path

AS_OF = date(2025, 3, 10)

# Note texts by what they say. The first five wordings are the ones the Workbench has met before.
NOTE_TEXTS = [
    "Held at depot awaiting address confirmation",
    "Carrier reports a delay at the sorting hub",
    "Parcel arrived damaged and the box was crushed",
    "Customer was not home, card left at the door",
    "Out of stock until next week",
    "Courier could not find the flat number, address needs to be confirmed with the customer",
    "Parcel stuck at the regional hub, carrier says two more days",
    "Customer sent a photo, the box was crushed and the lamp inside is broken",
    "Driver tried twice and nobody was home, parcel returned to the depot",
    "Warehouse says the item is out of stock, restock expected on Friday",
    "Customer called again and is very unhappy about the whole thing",
    "Please check this case when you can and call the customer back",
]
SHORT_NOTES = ["see previous", "no reply", "call back"]
STATUSES = ["PROCESSING", "SHIPPED", "SHIPPED", "DELIVERED", "CANCELLED", "SHIPPED", "PROCESSING"]
HISTORY_CLASHES = {50: "C-100010", 150: "C-100020", 250: "C-100030"}


def case_rows(n: int) -> list[list[str]]:
    rows: list[list[str]] = []
    for i in range(n):
        case_id = HISTORY_CLASHES.get(i, f"C-{2000 + i}")
        status = STATUSES[i % 7]
        promised = (AS_OF + timedelta(days=4 - (i * 7) % 23)).isoformat()
        if i % 97 == 5:
            promised = "10/03/2025"  # day first: the contract wants YYYY-MM-DD
        if i % 131 == 7:
            status = "SHIPPD"  # a typo
        if i % 199 == 11:
            case_id = f"C-{i}"  # too short for the pattern
        rows.append([case_id, f"O-{6000 + i}", status, promised])
        if i % 201 == 13:
            rows.append(list(rows[-1]))  # the same case again, on the next line
    return rows


def note_rows(n: int) -> list[dict[str, str]]:
    notes: list[dict[str, str]] = []
    for i in range(n):
        if i % 3 == 2:
            continue  # one case in three has no note at all
        count = 3 if i % 33 == 0 else 2 if i % 11 == 0 else 1
        for k in range(count):
            text = NOTE_TEXTS[(i + k * 5) % len(NOTE_TEXTS)]
            if i % 17 == 0 and k == count - 1:
                text = SHORT_NOTES[i % len(SHORT_NOTES)]  # the newest note is a few words
            notes.append({"note_id": f"N-{i}-{k}", "case_id": f"C-{2000 + i}", "text": text})
    for j in range(4):  # notes for cases that are not in the file
        notes.append({"note_id": f"N-X{j}", "case_id": f"C-{9000 + j}", "text": NOTE_TEXTS[j]})
    notes.append({"note_id": "N-E1", "case_id": "C-2001", "text": "   "})  # an empty note
    notes.append({"note_id": "N-E2", "case_id": "", "text": NOTE_TEXTS[2]})  # no case
    return notes


def shipment_rows(n: int) -> list[list[str]]:
    rows: list[list[str]] = []
    for i in range(n):
        if i % 9 == 4:
            continue  # one order in nine has no shipment row
        age = (i * 5) % 19  # days since the last scan: 0 to 18, so some are older than 14
        scan = (AS_OF - timedelta(days=age)).isoformat()
        if i % 151 == 17:
            scan = "2025-02-30"  # not a date
        carrier = "CARRIER_A" if i % 2 == 0 else "CARRIER_B"
        status = ["IN_TRANSIT", "HELD_AT_DEPOT", "RETURNED_TO_DEPOT", "DELIVERED"][i % 4]
        rows.append([f"O-{6000 + i}", carrier, status, scan])
        if i % 67 == 3:
            rows.append(list(rows[-1]))  # the same order again
    return rows


def write_batch(out: Path, cases: int = 400) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for name, header, rows in [
        ("cases.csv", ["case_id", "order_id", "order_status", "promised_date"], case_rows(cases)),
        (
            "shipments.csv",
            ["order_id", "carrier", "shipment_status", "last_scan_date"],
            shipment_rows(cases),
        ),
    ]:
        with open(out / name, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(header)
            writer.writerows(rows)
    (out / "notes.json").write_text(json.dumps(note_rows(cases), indent=1), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Write the Class 12 batch.")
    parser.add_argument("--out", type=Path, default=Path("fixtures/batch_b12"))
    parser.add_argument("--cases", type=int, default=400)
    args = parser.parse_args()
    write_batch(args.out, args.cases)
    print(f"wrote cases.csv, notes.json and shipments.csv for {args.cases} cases to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
