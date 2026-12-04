# Class 11 change log — PySpark: When Python Meets Big Data

**Version:** 0.9.0 → 0.10.0
**Starter:** `Python11-PySpark-When-Python-Meets-Big-Data/StarterCode/meridian_workbench` · **Final:** `Python11-PySpark-When-Python-Meets-Big-Data/FinalCode/meridian_workbench`

**Theme:** A Spark job now does the same deterministic preparation as the Python code. It reads the sources with explicit all-text schemas. It judges every row with the Python contract's own rules and reason text. It writes curated and rejected Parquet and a small, capped `review_candidates` table for the next class. Spark never calls a model: the package docstring says "No model call lives here". A parity check reads the Parquet back with pyarrow, with no Spark involved. It proves that Spark and the trusted Python code agree on counts, identifiers, mappings, rejection reasons and review candidates. No Python module from Classes 1 to 10 changed.

All paths below are relative to `meridian_workbench/`.

## Supplied in the starter

The starter is the Class 10 final code plus these files and changes. They were ready before class. The class builds on them.

- `src/meridian_workbench/spark/__init__.py`: an empty package. Its docstring says the package does deterministic preparation only.
- `src/meridian_workbench/spark/session.py`: `build_session(app_name, master)` is the one place that builds the `SparkSession`. It uses `DEFAULT_MASTER = "local[2]"` and `SHUFFLE_PARTITIONS = 4`. A comment says the default of 200 is far too many for a few thousand rows. It also turns the Spark UI off, sets the session time zone to UTC, turns adaptive execution off so the plans shown in class stay short and stable, and sets the log level to `ERROR`.
- `src/meridian_workbench/legacy.py`: `LEGACY_STATUS_MAP` maps the old system's codes: `OPEN`→`PROCESSING`, `SENT`→`SHIPPED`, `DONE`→`DELIVERED`, `VOID`→`CANCELLED`. `map_legacy_status(code)` trims, upper-cases, then maps. An unknown code passes through unchanged, so the judge rejects it with a reason. `None` stays `None`. The docstring says the Python proof and the Spark job both read this one table.
- `src/meridian_workbench/make_history.py`: `python -m meridian_workbench.make_history [--rows 2000] [--out history/cases_2024.parquet]` writes a repeatable Parquet export "from the old case system". It has other column names (`caseId`, `orderId`, `statusCode`, `promised`, `closedOn`, `agent`, `region`), real date columns and old status codes with stray spaces and mixed case. It also has broken rows on purpose: a wrong ID pattern, a blank ID, an undocumented code `LOST`, a missing date, a 1999 date and a repeated ID.
- `history/cases_2024.parquet`: the file that `make_history` writes.
- `fixtures/spark_dirty/`: a small set of dirty sources. `cases.csv` has 17 rows, `notes.json` has 7 notes and `shipments.csv` has 10 rows. The cases include a `07/03/2025` date, an impossible `2025-02-30`, the status `RETURNED`, lower-case `shipped`, a repeated `C-3004`, the short ID `C-12`, a 1999 date, a padded ` C-3010 `, empty fields and lower-case IDs. The shipments include repeated order IDs, an empty carrier, an empty order ID and a 2019 scan date. The notes include an empty note ID, an empty text, `see previous` and a tab inside a text.
- `tests/conftest.py`: a new session-scoped `spark` fixture shares one `SparkSession` for the whole run. It skips, with a reason, when pyspark or `java` is missing. `no_network` now lets loopback addresses through (`127.0.0.1`, `::1`, `localhost`), because Spark's Python side reaches its own JVM on 127.0.0.1. Every other address is still refused.
- `pyproject.toml`: a new `spark` extra (`pyspark==4.0.1`, `pyarrow==18.1.0`, `pandas==2.2.3`, `numpy==2.1.3`), a new `spark` pytest marker, and a mypy override that ignores missing imports for `pyarrow`.
- `requirements.txt`: the same four pins.
- `README.md`: the same file as the Class 10 final README.

## Added

### Spark package (`src/meridian_workbench/spark/`)

- `schemas.py`: explicit schemas, so the schema never depends on the data.
  - `CASES_SCHEMA`, `NOTES_SCHEMA`, `SHIPMENTS_SCHEMA`: every field is `StringType`, so a bad value stays visible instead of changing the column type.
  - `HISTORY_SCHEMA`: the old file's names and types. `promised` and `closedOn` are `DateType`. A comment says this is not the current contract.
  - `JUDGE_INPUT_FIELDS` and `REJECTED_SCHEMA` (`source`, `row_number`, `category`, `reason`).
- `readers.py`: files in, DataFrames out, with row numbers that match the Python readers.
  - `with_row_numbers(df, first)`: puts a `row_number` column first, using `rdd.zipWithIndex()`. The rows are not reordered.
  - `read_cases_csv` and `read_shipments_csv`: explicit schema, `mode="PERMISSIVE"`, numbered from 2 because line 1 is the header.
  - `read_notes_json`: `multiLine=True`, because `notes.json` is one JSON list over many lines. Numbered from 1.
  - `legacy_status_expression(column)`: the legacy map as a Spark `create_map`. It trims, upper-cases and maps. Unknown codes pass through through `coalesce`.
  - `read_cases_history(spark, path)`: reads the Parquet with `HISTORY_SCHEMA`. It renames `caseId` and `orderId`, maps `statusCode` to `order_status`, formats `promised` as `yyyy-MM-dd` text, and drops `closedOn`, `agent` and `region`. Numbered from 1.
- `judge.py`: the rules of `judge.py` and `contracts.py` as native column expressions. The reasons are built to read exactly like the Python ones, so parity can compare them as text.
  - Constants: `STATUSES` (from `OrderStatus`), `DATE_SHAPE`, `CASE_PATTERN` and `ORDER_PATTERN` (`^C-[0-9]{4,7}$`, `^O-[0-9]{4,7}$`), and `RANGE_TEXT` built from `contracts.EARLIEST_DATE` and `LATEST_DATE`.
  - `strip(name)`: works like Python's `str.strip`, Unicode whitespace included. It uses a `(?U)` regex that also covers `\x1c-\x1f`. The docstring says `F.trim` removes spaces only.
  - `parsed_date(name)`: `try_to_timestamp(..., "yyyy-MM-dd")` cast to date. A wrong shape or an impossible date gives null. It does not raise.
  - `required`, `date_reason`, `status_reason`: the same reason words as `parsing.py`: `is empty`, `is not YYYY-MM-DD`, `is not a real calendar date` and `is not one of ...`.
  - `_contract_reason`: joins every failing contract check with `; `, in field order, the way pydantic reports them.
  - `judge_cases(df, source)` returns `(curated, rejected)`. Checks run in this order: MALFORMED (first failing field), then CONTRACT (ID patterns and date range), then DUPLICATE. The duplicate check is a window on `case_id` ordered by `row_number`. A comment marks it as "the shuffle". The duplicate reason is `case_id X already appears on row N; first_wins keeps that row`. Curated cases are trimmed and carry a real `promised_date`.
  - `judge_notes(df, source)`: `note_id`, `case_id` and `text` are required. Kept notes are trimmed and `row_number` becomes `position`.
  - `judge_shipments(df, source)`: required fields and the scan date first, then the date range. A later row for an `order_id` that already has an accepted row is a DUPLICATE, even when that later row is broken itself. The docstring says this is the order the Python judge checks in. The reason is `order_id X already has a shipment; the first row is kept`.
- `candidates.py`: the attention and eligibility rules as expressions. Spark prepares and never asks a model.
  - `with_attention(cases, as_of)`: adds `attention_reason` (`CLOSED`, `OVERDUE_NOT_CLOSED` or `ON_TIME`), `needs_attention` and `days_overdue`, which is 0 unless the case is flagged. This is `rules.needs_attention` in bulk.
  - `latest_note(notes)`: one row per case. The last note in the file wins, as in `pipeline._latest_note`. It also adds `note_count`.
  - `word_count(column)`: equal to `len(text.split())`.
  - `all_flagged(cases, notes, shipments, *, as_of, min_words)`: flagged cases, left-joined with their latest note and their shipment (with `scan_age_days`). `eligibility` is `NO_NOTE`, `SKIPPED_SHORT` or `ELIGIBLE`, with an `eligibility_reason`. The short reason reuses `eligibility.SKIPPED_SHORT`. It renames `source` to `case_source` and `row_number` to `case_row`.
  - `REVIEW_COLUMNS`: the 15 columns of the candidate table.
  - `review_candidates(flagged, max_candidates)`: eligible rows only, oldest problems first (`days_overdue` descending, then `case_id`), then `limit(max_candidates)`. The docstring says sorting before the limit keeps the cap deterministic.
- `estimate.py`: how many calls a run would make and what they would cost. Arithmetic only.
  - `CostEstimate`: a frozen dataclass with model, prompt version, candidates, input tokens, typical and capped output tokens, typical and ceiling cost, and `price_as_of`.
  - `prompt_fixed_chars(version)`: the length of the rendered prompt with an empty note.
  - `typical_reply_tokens(recorded)`: the average recorded reply in `fixtures/recorded_responses.json`, as characters / 4.
  - `estimate_cost(...)`: input tokens are `(candidates × fixed prompt chars + note chars) // 4`. The typical and ceiling costs come from `cost.token_cost`, rounded to 6 places. Prices come from `config/prices.toml`, which the docstring calls "a dated assumption and not a quote".
- `vertical_slice.py`: `python -m meridian_workbench.spark.vertical_slice`, one thin run through the whole path.
  - `SliceResult(counts, manifest)`.
  - `write_parquet(df, path)`: `coalesce(1)` and overwrite mode, so a rerun is safe.
  - `quality_gate(counts, max_share)`: the Python gate (`reconcile.check_quality`) with the same words, on counts that Spark produced. It raises `QualityGateFailed`.
  - `run_slice(spark, data_dir, history, out, *, as_of, min_words, max_candidates, model, prompt_version, max_output_tokens, max_quarantine_share=0.05)`. It caches and judges `cases.csv`, `notes.json` and `shipments.csv`, plus the history file when one is given. History cases are unioned into the curated cases, and the attention columns are added. It writes `curated/cases`, `curated/notes`, `curated/shipments` and `rejected`. Then it checks the gate. A comment says the rejected rows are already on disk at that point, as in Python. Next it builds the flagged set and writes `review_candidates`. It writes `manifest.json` last.
  - `main()`: flags `--data`, `--history`, `--no-history`, `--out` (default `outputs/spark`), `--as-of` (default: the settings batch date) and `--max-candidates` (default: `max_calls_per_run`, or 200 when that is 0). When the gate fails it prints `HALTED: ...` and exits with code 2.
  - `_report`: prints one line per source in the Python run's format (`input`, `accepted`, `quarantined`, `reconciled yes`). Then it prints a flagged summary, a `review_candidates: N rows written (cap C), model calls made: 0` line and `spark jobs run: N`.
- `parity.py`: `python -m meridian_workbench.spark.parity`. It proves that Spark and Python agree. The trusted side is the unchanged Python code: `judge.py`, `reconcile.py`, `rules.py` and `eligibility.py`.
  - `Check(name, size, differences)`, with an `ok` property.
  - `read_table(path)`: reads a Parquet folder into a list of dicts with pyarrow only.
  - `python_cases(source)`: `judge.iter_cases` and then `reconcile.iter_unique_cases(..., "first_wins")`.
  - `history_source(path)`: maps the history Parquet onto the current contract with `legacy.map_legacy_status`, as a `MemoryRecordSource` numbered from 1.
  - `_diff(label, python, spark)`: empty when the two are equal. Otherwise it gives both lengths and up to two examples from each side.
  - `run_parity(data_dir, history, out, *, as_of, min_words, cap)` returns five checks:
    - counts: compared against the manifest and against the Parquet rows.
    - identifiers: case IDs per source, note IDs and shipment order IDs.
    - mappings: status, attention reason and days overdue per case.
    - rejection reasons: source, row, category and reason.
    - review candidates: rebuilt in Python with `skip_reason`, then sorted and capped.
  - `main()`: the same flags as the slice. It prints `PASS` or `FAIL <check> (N compared)` for each check, with indented differences, and then `PARITY: PASS` or `PARITY: FAIL`. The exit code is 0 or 1.

### Tests

- `tests/test_spark_boundary.py`: no model code may be reachable from Spark.
- `tests/test_spark_slice.py`: Spark must agree with Python on clean and on dirty data.

Details are in the Tests section below.

### Docs

- `docs/spark_slice.md`: the Spark slice in one page (see Docs & terminology).

### Other

- `spark-warehouse/`: an empty folder at the project root (see Notes).

## Changed

- `pyproject.toml`: the version is now `0.10.0`. Nothing else changed in this file.
- `README.md`:
  - The expected check results are now `355 passed, 1 xfailed` and `Success: no issues found in 95 source files`. They were `311 passed, 1 xfailed` and `82 source files`.
  - New section "Spark slice (Class 11)". It shows the two commands, says that Java 17 or newer must be on the PATH, and lists what is written to `outputs/spark/`.
- `docs/terminology.md`: 11 new rows (see Docs & terminology).
- No other file changed. `diff -rq` shows no change to any existing module in `src/`, to `tests/`, `config/`, `data/`, `fixtures/`, `golden/`, `sample_output/`, `app/`, `.github/`, `requirements.txt` or `.gitignore`.

## Removed

- Nothing.

## Behaviour changes / outputs

- `python -m meridian_workbench` is unchanged. No module it imports was edited, so its console output, its batch files and `sample_output/` stay as they were.
- New: `python -m meridian_workbench.spark.vertical_slice`.
  - It reads `data/cases.csv`, `data/notes.json`, `data/shipments.csv` and `history/cases_2024.parquet`. `inventory.csv` is not read.
  - It writes these Parquet folders under `outputs/spark/`: `curated/cases`, `curated/notes`, `curated/shipments`, `rejected` and `review_candidates`. Then it writes `manifest.json`, last.
  - `curated/cases` holds `source`, `row_number`, `case_id`, `order_id`, `order_status`, `promised_date`, `attention_reason`, `needs_attention` and `days_overdue`.
  - `manifest.json` holds these keys: `as_of`, `spark_version`, `files` (the counts per source), `flagged`, `eligible`, `no_note`, `skipped_short`, `min_note_words`, `cap`, `written`, `left_out_by_cap`, `model_calls_made` (always 0) and `estimate` (the `CostEstimate` fields).
  - When the quality gate fails (an empty file, or too many quarantined rows) it prints `HALTED: ...` and exits with code 2, like the Python run.
- New: `python -m meridian_workbench.spark.parity`. It reads `outputs/spark/` and the same inputs. It prints one `PASS` or `FAIL` line per check and then `PARITY: PASS` or `PARITY: FAIL`. It exits with 0 on a pass and 1 on a fail.
- On the sample data the Spark run flags 4 cases: 2 eligible, 1 too short and 1 without a note. The review candidates are `C-1002` and `C-1006`, as pinned by `test_the_sample_run_flags_the_same_four_cases_as_the_python_run`.
- No model call is made by either command.

## Tests

- `tests/test_spark_boundary.py` (marker `unit`). It parses the source with `ast` and needs no `SparkSession`.
  - `test_a_spark_module_imports_no_model_code`: runs once for each `spark/*.py` file (9 files). It fails if a module imports `providers`, `llm_client`, `vendor_sim`, `gateway`, `async_ai`, `aio`, `retry` or `anthropic`.
  - `test_no_module_the_spark_package_reaches_imports_the_sdk`: follows every `meridian_workbench` import from the package, however deep. It fails if any of them reaches `anthropic`. It asserts that `providers` is never reached. It also asserts that `cost` is reached, which proves the walk really follows imports, since `spark.estimate` uses `cost.py`.
- `tests/test_spark_slice.py` (marker `spark`, using the shared `spark` fixture). Two module fixtures run `run_slice` into a temporary folder and then `run_parity`. Both use as-of `2025-03-10`, `min_words=3`, cap 200 and `max_quarantine_share=1.0`. `clean` uses `data/` and the history Parquet. `dirty` uses `fixtures/spark_dirty/` with no history.
  - Parity on the sample and the history file: each of the 5 checks has no differences and compares more than zero items.
  - Parity on the dirty fixture: the same 5 checks.
  - On the sample run: 4 flagged, 2 eligible, 1 short, 1 with no note, and the candidates are `C-1002` and `C-1006`.
  - `model_calls_made` is 0, and the estimate's candidate count equals the rows written.
  - With a cap of 1 on the dirty fixture, only `C-3015` is kept (nine days overdue). `left_out_by_cap` is `eligible - 1`, and parity still holds.
  - The curated cases table has exactly the 9 expected columns. The history file's `agent`, `region` and `closedOn` are gone.
  - A CSV row number is its line number: 2 to 8 for `data/cases.csv`.
  - The Spark status mapping equals `map_legacy_status`. There are 11 inputs, including `None`, blanks, a tab, non-breaking spaces and `LOST`.
  - `word_count` equals `len(text.split())`, on 5 inputs.
  - An inferred schema turns `promised_date` into a date. The explicit schema keeps every column as text.
  - `try_to_timestamp` gives null for `2025-02-30`, while `to_date` raises `CANNOT_PARSE_TIMESTAMP`.
  - `quality_gate` gives the same message as `reconcile.check_quality` for 16/10, 20/2 and 0/0 rows.
- Counts stated in the README: `311 passed, 1 xfailed` before and `355 passed, 1 xfailed` after. mypy: `82` source files before and `95` after.
  - The starter README is the unchanged Class 10 README. Its `82` does not count the four `.py` files the starter supplied (`spark/__init__.py`, `spark/session.py`, `legacy.py`, `make_history.py`). 82 + 4 supplied + 9 new files makes 95.
- No existing test file changed.

## Docs & terminology

- `docs/spark_slice.md` (new) has four parts:
  - What runs where. The driver builds the plan, reads the counts and writes `manifest.json`. The executors read files, run the judge and the window, and write Parquet. Neither runs any model call, cap, rate limit or cache. Those live outside Spark, in Class 12.
  - What triggers computation. Transformations (`select`, `filter`, `withColumn`, `join`, `groupBy`) only add to a plan. Actions (`count`, `show`, `collect`, `take`, a write) run it. Each action runs the plan again unless the data was cached.
  - Six rules:
    1. Read text sources with an explicit all-string schema and parse in expressions.
    2. Use native expressions. A Python UDF is a last resort, and a model call is never a UDF.
    3. Row numbers match the Python readers.
    4. One legacy status table (`legacy.py`) serves both sides.
    5. `parity` must print `PARITY: PASS` before `review_candidates` is used.
    6. `review_candidates` is bounded by `max_calls_per_run`, ordered by days overdue and written with its reasons.
  - What Spark writes: the folders under `outputs/spark/`.
- `docs/terminology.md`: new rows for Driver, Executor, Partition, SparkSession, Lazy transformation, Action, Shuffle (shown as `Exchange` in the plan), Parquet, UDF, Parity and Review candidate.
- `README.md`: the new "Spark slice (Class 11)" section and the new check counts.

## Teaching scratch scripts

These live in `TeachingScripts/scratch/`. Their usage lines run them from the project folder as `python scratch/...`. Several read the big export in `scratch/export` from Class 8's `make_export`.

- `prove.py`: runs the checks, rebuilds the trusted outputs and prints a short fingerprint of each, compared with `scratch/before.txt`. It is the same file as in Class 10.
- `s1_python_baseline.py`: times the Python judge on the big export (cases, notes and shipments). It is the trusted side and the clock for the Spark side.
- `s2_driver.py`: driver, executors, partitions and `SparkSession` on this machine, with numbers. It shows the session start time, the parallelism, the shuffle partitions, the rows in each partition after `repartition(4)`, and the driver's process ID next to the worker process IDs.
- `s3_read.py`: an inferred schema against an explicit one on the clean and the dirty `cases.csv`. Then `notes.json` with and without `multiLine`, and the history Parquet before and after `read_cases_history`.
- `s4_transform.py`: `select`, `filter`, rename, drop and status normalisation. Strict date parsing against `try_to_timestamp` and `try_cast`. Counting nulls against `dropna()`.
- `s5_collect.py`: why an unrestricted `collect()` is unsafe. `count`, `take` and `limit` succeed, and `collect()` fails under a 2 MB `spark.driver.maxResultSize`.
- `s5_lazy.py`: transformations run nothing. `count()` is an action and runs again each time, until `cache()`. A window plan shows `Exchange`.
- `s6_numbering.py`: what matching Python's row numbers costs. A plain read against `read_cases_csv` on the same 200,000-row file.
- `s6_readback.py`: reads `outputs/spark/` with pandas and pyarrow only, with no Spark and no Java. It shows row counts, rejected rows by source and category, the review candidates and the manifest keys.
- `s6_udf.py`: days overdue three ways: a native expression, a Python UDF and a pandas UDF. They give the same sum and are timed. The UDF plan shows `BatchEvalPython`.
- `s7_break_parity.py`: copies `outputs/spark`, changes one history status from SHIPPED to DELIVERED and rewords one rejection reason, then runs `run_parity` to watch it fail.
- `s8_fake_model.py`: SIMULATED, with no money and no network. A fake paid call inside a UDF is paid again on every action and on every task retry (`local[2,3]`). Nothing inside Spark can enforce a cap, a rate limit or a cache.
- `s9_estimate.py`: on the big export, it counts flagged cases by eligibility. It estimates calls and cost for the settings cap and for every eligible note with `estimate_cost`. No call is made.
- `s10_whitespace.py`: compares Python's `str.strip` with `F.trim`, an ASCII `\s` regex and `judge.strip`. It uses a tab, non-breaking spaces, ideographic spaces and plain spaces.

## Notes

- The README says both Spark commands "end with a clear line: `PARITY: PASS` or `FAIL`". Only `parity` prints that line. `vertical_slice` ends with `spark jobs run: N`.
- The `parity.py` docstring and the terminology row for "Parity" name four things that must be equal. `run_parity` returns five checks, because it also checks review candidates.
- The two new test files hold 46 test cases by a static count: 10 in `test_spark_boundary.py` and 36 in `test_spark_slice.py`. The README's passed count rises by 44 (311 → 355). I did not run the tests to settle the difference.
- `spark-warehouse/` is an empty folder in Final, and the Final structure file lists it. No code or doc refers to it, and `.gitignore` does not list it. It is Spark's default warehouse folder name, so it looks like a by-product of running Spark from the project folder.
- `tests/conftest.py` imports `pyspark.sql.SparkSession` at module level. So the `pytest.importorskip("pyspark")` inside the `spark` fixture cannot skip anything: without pyspark, `conftest.py` fails to import and no test runs. That includes `test_spark_boundary.py`, which needs no Spark. This came with the starter and is unchanged.
- `run_slice` builds `flagged` and `review_candidates` from `cases` (only `cases.csv`), not from `curated_cases`. History rows are judged, written to `curated/cases` and counted, but they never become review candidates. `run_parity` builds its expected candidates from the first source only, so the two sides agree. The docs do not say this.
- `vertical_slice.py` loads `config/prices.toml` and `fixtures/recorded_responses.json` by relative path. The `--history` and `--out` defaults are relative too. Both commands therefore expect to run from the project folder.
- `vertical_slice.main()` stops the session on success and on a gate failure, but not when any other exception is raised.
- `schemas.JUDGE_INPUT_FIELDS` and `schemas.REJECTED_SCHEMA` are defined but not used anywhere in `src/`, `tests/` or the scratch scripts.
- `docs/terminology.md` points to `scratch/s2_driver.py`, `scratch/s5_lazy.py`, `scratch/s6_udf.py` and `outputs/spark/review_candidates/`. None of these exist in `meridian_workbench/`. The scripts are in `TeachingScripts/scratch/`, and `scratch/` and `outputs/` are in `.gitignore`.
- Some docs were not updated for Spark:
  - The README "Project layout" does not list `spark/`, `legacy.py`, `make_history.py`, `history/` or `docs/spark_slice.md`.
  - The README marker lists still name only `unit`, `contract`, `regression`, `e2e` and `capability`.
  - "Requirements" names only Python and Git. Java appears only in the Spark section.
  - `docs/testing_policy.md` does not mention Spark or the `spark` marker.
- `.github/workflows/ci.yml` is unchanged. It installs `requirements.txt`, which now includes pyspark, but it has no step that installs Java. The `spark` fixture skips when `java` is not on the PATH.
- Small style points:
  - `spark/judge.py` has one blank line, not two, between `strip` and `_empty`.
  - `test_spark_slice.py` has a `# noqa: E501` on a short line.
  - `test_spark_boundary.py` copies a list with `[p for p in SPARK_FILES]`.
  - `vertical_slice.py` uses `assert totals is not None` outside tests and writes `estimate.__dict__` into the manifest.
  - `s5_lazy.py` hard-codes `scratch/export/cases.csv` where the other scripts take a path argument.
