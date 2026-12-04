"""What an append-mode write does on a rerun, versus the staged swap."""

import tempfile
from pathlib import Path

import pyarrow.parquet as pq

src = next(Path("outputs/pipeline").glob("*/current/curated/shipments"))
table = pq.read_table(src)
out = Path(tempfile.mkdtemp()) / "shipments"
out.mkdir()
for attempt in (1, 2):
    pq.write_table(table, out / f"part-attempt-{attempt}.parquet")
    n = sum(pq.read_metadata(p).num_rows for p in out.glob("*.parquet"))
    print(f"append mode, attempt {attempt}: {n} rows on disk")
print(f"the staged swap, any number of attempts: {table.num_rows} rows")
