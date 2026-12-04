"""Read what Spark wrote with pandas and pyarrow only. No Spark, no Java: any tool can read Parquet.

Usage: python scratch/s6_readback.py
"""

import json
from pathlib import Path

import pandas as pd

out = Path("outputs/spark")
pd.set_option("display.width", 140)
pd.set_option("display.max_colwidth", 60)
for name in ("curated/cases", "curated/notes", "curated/shipments", "rejected", "review_candidates"):
    table = pd.read_parquet(out / name)
    print(f"{name:20} {len(table):5} rows, columns: {list(table.columns)}")
rejected = pd.read_parquet(out / "rejected")
print("\nrejected rows by source and category:")
print(rejected.groupby(["source", "category"]).size().to_string())
print("\nfirst rejected rows:")
print(rejected.sort_values(["source", "row_number"]).head(4).to_string(index=False))
print("\nreview_candidates:")
print(pd.read_parquet(out / "review_candidates")[["case_id", "case_source", "case_row", "note_id", "eligibility", "days_overdue", "shipment_status", "scan_age_days"]].to_string(index=False))
manifest = json.loads((out / "manifest.json").read_text())
print("\nmanifest keys:", list(manifest))
