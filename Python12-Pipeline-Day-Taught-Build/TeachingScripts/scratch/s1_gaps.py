"""What the Class 11 slice leaves open, on the Class 12 batch. Reads its output with pyarrow only."""

import json
import sys
from collections import Counter
from pathlib import Path

import pyarrow.parquet as pq

out = Path(sys.argv[1])
cases = pq.read_table(out / "curated" / "cases").to_pylist()
repeats = {k: v for k, v in Counter(r["case_id"] for r in cases).items() if v > 1}
print(f"curated cases: {len(cases)} rows, {len(set(r['case_id'] for r in cases))} distinct case_id")
print(f"case_id in the table twice: {sorted(repeats)}")
for r in cases:
    if r["case_id"] in repeats:
        print(f"   {r['case_id']} from {r['source']:20} row {r['row_number']}")
manifest = json.loads((out / "manifest.json").read_text())
cands = pq.read_table(out / "review_candidates").to_pylist()
print(f"review_candidates: {len(cands)} rows; columns carry scan_age_days: "
      f"{sorted(set(c['scan_age_days'] for c in cands if c['scan_age_days'] is not None))[-3:]}")
stale = [c for c in cands if c["scan_age_days"] is not None and c["scan_age_days"] > 14]
print(f"candidates whose shipment scan is older than 14 days: {len(stale)}")
print("manifest keys:", ", ".join(sorted(manifest)))
print("batch id in the manifest:", "batch_id" in manifest, "| attempt id:", "attempt_id" in manifest)
