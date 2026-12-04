# The Spark slice

Spark does deterministic preparation only. It never calls a model. Python still decides, and Spark must say the same thing.

## What runs where

| Part | Runs on | Examples here |
|---|---|---|
| Driver | One process: your script | Builds the plan, reads the counts, writes `manifest.json` |
| Executors | Worker processes (threads and processes on this machine, other machines on a cluster) | Reading files, the judge, the window, writing Parquet |
| Neither | Outside Spark, in Class 12 | Every model call, the cap, the rate limit, the cache |

## What triggers computation

Transformations (`select`, `filter`, `withColumn`, `join`, `groupBy`) only add to a plan. An action (`count`, `show`, `collect`, `take`, a write) runs it. Each action runs the plan again unless the data was cached.

## Rules we keep

1. Read text sources with an explicit schema, all strings. Parse in expressions, so that a bad value is rejected with a reason, not turned into null.
2. Use native column expressions. A Python UDF is a last resort, and a model call is never a UDF.
3. Row numbers match the Python readers: CSV rows count from 2, notes and Parquet rows from 1.
4. One table maps the old system's status codes (`legacy.py`). Python and Spark both read it.
5. `python -m meridian_workbench.spark.parity` must print `PARITY: PASS` before `review_candidates` is used.
6. `review_candidates` is bounded by `max_calls_per_run`, ordered by days overdue, and written with its reasons.

## What Spark writes

`outputs/spark/curated/{cases,notes,shipments}/`, `outputs/spark/rejected/`, `outputs/spark/review_candidates/` (Parquet folders) and `outputs/spark/manifest.json`, written last.
