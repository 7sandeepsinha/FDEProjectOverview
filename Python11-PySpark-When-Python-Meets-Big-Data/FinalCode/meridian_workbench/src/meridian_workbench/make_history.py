"""Write the historical case file: python -m meridian_workbench.make_history.

A fixed pattern, so the same --rows always gives the same file. It plays the part of an export
from the old case system: other column names, a real date type, old status codes, an agent column
we must not carry forward, and a few broken rows so the judge has something to catch.
"""

import argparse
from datetime import date, timedelta
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

CODES = [" done", "SENT", "open ", "VOID", "Done", "sent"]


def history_rows(rows: int) -> dict[str, list[object]]:
    base = date(2024, 1, 5)
    cols: dict[str, list[object]] = {
        k: []
        for k in ["caseId", "orderId", "statusCode", "promised", "closedOn", "agent", "region"]
    }
    for i in range(rows):
        case_id: str | None = f"C-{100000 + i}"
        promised: date | None = base + timedelta(days=i % 300)
        code: str | None = CODES[i % len(CODES)]
        if i % 250 == 7:
            case_id = f"c-{i}"  # wrong pattern
        if i % 400 == 11:
            case_id = "   "  # blank
        if i % 333 == 5:
            code = "LOST"  # a code the old system never documented
        if i % 500 == 3:
            promised = None
        if i % 700 == 9:
            promised = date(1999, 12, 31)  # before the contract's earliest date
        if i % 600 == 599:
            case_id = f"C-{100000 + i - 1}"  # repeats the row before it
        cols["caseId"].append(case_id)
        cols["orderId"].append(f"O-{300000 + i}")
        cols["statusCode"].append(code)
        cols["promised"].append(promised)
        cols["closedOn"].append(None if i % 5 == 0 else base + timedelta(days=i % 300 + 2))
        cols["agent"].append(f"agent-{i % 37:03d}")
        cols["region"].append(None if i % 9 == 0 else ["EU", "US", "APAC"][i % 3])
    return cols


def write_history(path: Path, rows: int) -> None:
    schema = pa.schema(
        [
            ("caseId", pa.string()),
            ("orderId", pa.string()),
            ("statusCode", pa.string()),
            ("promised", pa.date32()),
            ("closedOn", pa.date32()),
            ("agent", pa.string()),
            ("region", pa.string()),
        ]
    )
    table = pa.table(history_rows(rows), schema=schema)
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, path, row_group_size=500, compression="snappy")


def main() -> int:
    parser = argparse.ArgumentParser(description="Write the historical case file.")
    parser.add_argument("--rows", type=int, default=2000)
    parser.add_argument("--out", type=Path, default=Path("history/cases_2024.parquet"))
    args = parser.parse_args()
    write_history(args.out, args.rows)
    print(f"wrote {args.rows} historical cases to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
