"""What does matching Python's row numbers cost? Same 200,000-row file, with and without them.

Usage: python scratch/s6_numbering.py scratch/export/cases.csv
"""

import sys
import time
from pathlib import Path

from meridian_workbench.spark.readers import read_cases_csv
from meridian_workbench.spark.schemas import CASES_SCHEMA
from meridian_workbench.spark.session import build_session

spark = build_session("s6-numbering")
spark.read.csv(sys.argv[1], header=True, schema=CASES_SCHEMA).count()  # warm-up, not timed
for label, frame in (
    ("plain read", spark.read.csv(sys.argv[1], header=True, schema=CASES_SCHEMA)),
    ("read + row numbers", read_cases_csv(spark, Path(sys.argv[1]))),
):
    start = time.perf_counter()
    rows = frame.count()
    print(f"{label:20} {rows} rows counted in {time.perf_counter() - start:.2f} seconds")
spark.stop()
