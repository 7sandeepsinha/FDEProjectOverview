# Class 12 change log — Pipeline Day (taught build)

**Version:** 0.10.0 → 0.11.0
**Starter:** `Python12-Pipeline-Day-Taught-Build/StarterCode/meridian_workbench` · **Final:** `Python12-Pipeline-Day-Taught-Build/FinalCode/meridian_workbench`

**Theme:** One batch goes from files to an operator-ready result with one command. The class fills in the six-stage Spark job that the starter left as a shell: read, validate, transform, join, quality_check, write. Inputs, grain, ids and thresholds are declared before Spark starts. Notes and shipments become one row per key before they are joined. Quality checks are plain functions with block, warn and info severities. The write goes through a staging folder, with the manifest written last, and a rerun of the same batch gives the same hashes. Then Spark stops. A capped AI step reads only a finished, unchanged run. A publish gate on a held-out set decides PUBLISHED or HELD, and the operator screen shows the run. The model is a simulated stand-in: no network, no key, no cost.

The starter already contained `config/pipeline.toml` (inputs, outputs, quality thresholds, candidate limits), `config/quality.toml` (`[ai_gate]` and `[run_gate]`), `golden/heldout_set.json`, `fixtures/batch_b12/` (written by `make_batch.py`), `history/cases_2024.parquet`, `batch_model.py` (the simulated stand-in model), `run_files.py` (pyarrow read-back, content hashes, `verify_run`), `spark/outputs.py` (`write_parquet`, `replace_current`) and `errors.QualityGateFailed`. Its `spark/job.py` was a shell: the six stage methods raised `NotImplementedError` with the session section that fills each one in (Sections 3 to 6), and there was no `main()`. The changes below are what the class adds.

## Added

### Spark job pieces (`src/meridian_workbench/spark/`)

- `spark/job_config.py`: what one run may read, must prove and where it writes, declared once before Spark starts.
  - `Source` (frozen dataclass: name, file, kind, required, grain, keys) and `SOURCES`: `cases.csv`, `notes.json` and `shipments.csv` are required; `cases_2024.parquet` (history) is optional. `CASE_GRAIN` and `IDENTIFIERS` (`case_id`, `order_id`).
  - `Thresholds` and `PipelineConfig` (frozen). `PipelineConfig` has `batch_dir`, `current`, `path_of(source)` and `declared()` (history only when it is given).
  - `batch_id_for(as_of, files)`: `B-` plus 12 hex characters of a SHA-256 over the date and each file's SHA-256 (or `missing`). The same files and the same date always give the same id.
  - `next_attempt_id(batch_dir)`: `A-001`, `A-002`, ... counted from the `started` lines in `attempts.jsonl`. A crashed attempt still counts. `record_attempt(...)` appends one JSON line.
  - `rules_version(config)`: `R-` plus 8 hex characters over the legacy status map, the candidate order (`CANDIDATE_ORDER = "days_overdue desc, case_id asc"`), the hold states, `max_scan_age_days`, `min_note_words` and `max_candidates`. Same batch and same rules version must give the same hashes.
  - `load_config(...)`: reads `config/pipeline.toml`. Keyword overrides for the data folder, history (`"default"`, a path, or `None`), output root, `max_quarantine_share` and `max_candidates`.
- `spark/joins.py`: aggregate first, then join.
  - Clearance values `HISTORICAL`, `NOT_FLAGGED`, `NO_NOTE`, `SHORT_NOTE`, `HELD_STALE_SHIPMENT`, `CLEARED`; shipment states `FRESH`, `STALE`, `MISSING`.
  - `aggregate_notes(notes)`: one row per `case_id` with the newest note (highest `position`, `note_id` breaks a tie) and `note_count`.
  - `shipment_facts(shipments, as_of, max_age_days)`: one row per `order_id` with `scan_age_days` and FRESH or STALE.
  - `join_facts(cases, notes_one, ships_one)`: cases LEFT JOIN notes LEFT JOIN shipments, then `has_note`, `has_shipment` and `shipment_state` (MISSING when there is no shipment).
  - `with_clearance(joined, min_words=..., hold_states=...)`: adds `note_words` and `clearance`. The first reason that applies wins. Rows not from `cases.csv` are HISTORICAL and are never sent to a model.
- `spark/quality.py`: the quality decisions as plain functions on plain numbers. No Spark.
  - `Check` (name, severity, status, observed, threshold, detail).
  - `evaluate_checks(measured, thresholds)`: required sources (block); per source, `reconciled` and `quarantine share` (block; an empty source fails); `case grain` (block); `join amplification` (block); shipment coverage of flagged cases (warn); shipment freshness of flagged cases (warn); orphan notes (info).
  - `outcome_of(checks)`: HALTED if any check FAILs, PASSED_WITH_WARNINGS if any WARNs, else PASSED. Also `blocking()` and `checks_as_dicts()`.
- `spark/rerun_check.py`: `python -m meridian_workbench.spark.rerun_check` runs the same batch twice and compares.
  - `snapshot(run)` (no Spark): batch id, attempt id, rules version, table facts, sorted case ids, quarantined `source#row`, candidate ids in order.
  - `compare(a, b)`: one row per item. Only the attempt id may differ.
  - `print_comparison(rows)`: prints a table and `IDEMPOTENT: yes` or `NO`. Exit 0 or 1.

### Python steps after Spark (`src/meridian_workbench/`)

- `enrich.py`: the AI step. `python -m meridian_workbench.enrich --run <batch>/current [--max-calls N] [--drift]`.
  - `RunNotTrusted` and `load_trusted_candidates(run)`: refuses a run with no `manifest.json`, or whose tables no longer match the manifest. Reads `review_candidates` with pyarrow and sorts by `days_overdue` descending, then `case_id`, whatever the file order.
  - `enrich_run(run, settings, caller, *, simulated, candidates=None)`: one `SuggestRequest` per candidate through `async_ai.suggest_batch`, with a `SuggestionCache` at `<batch>/suggestion_cache.json` and a `CallBudget(max_calls_per_run)`. Writes `ai/suggestions.json`, `ai/ai_report.json`, `ai/operator_rows.json` and `ai/review_queue.csv` (`REVIEW_COLUMNS`). The report holds counts by status, calls made, reused from cache, skipped by the cap, tokens, cost (`cost.token_cost` with `config/prices.toml`), p50 and p95 latency of live calls, step seconds, the human review count and the review share.
  - `review_of(status, review_required, reason)`: `None` when no person is needed, otherwise a fixed reason (`abstained: ...`, `invalid reply: ...`, `no answer: ...`, or "the model asked for a review").
  - `settings_for_ai(base, max_calls)`: live mode, `api_key` falls back to `"simulated"`, optional call cap. Also `percentile`, `meta_of` and `NO_META`.
  - The module docstring says facts in `curated/` are never opened for writing here.
- `publish.py`: the publish gate. `python -m meridian_workbench.publish --run <batch>/current [--drift]`. Exit 0 for PUBLISHED, 3 for HELD.
  - `load_gates()` reads `config/quality.toml`.
  - `heldout_evaluation(settings, caller, path=HELDOUT)`: runs `evaluation.evaluate` on `golden/heldout_set.json` with `output_dir` in a temporary folder, so every evaluation starts with an empty cache.
  - `decide(quality_report, ai_report, heldout, gates)`: gate lines for the Spark quality gate (not HALTED), the four held-out measures in `AI_MEASURES` against the `[ai_gate]` minimums, and the review share and run cost against the `[run_gate]` maximums. Any failed line means HELD, with a reason per line.
  - `publish_run(run, settings, caller)`: writes `ai/heldout_evaluation.json` and `publish.json` (status, `facts_published: true`, `suggestions_published`, reasons, gate lines, held-out set version and case count, model, prompt version).
- `pipeline_day.py`: `python -m meridian_workbench.pipeline_day [--data] [--out] [--as-of] [--max-calls] [--max-quarantine-share] [--drift]`. Runs `CasePipelineJob`, stops Spark in a `finally`, then runs `enrich_run` (simulated) and `publish_run` (with a caller whose faults are off), and prints `pipeline_headline`. A halted job prints the failing checks and "no model call was made" and returns 2.

### Tests and docs

- `tests/test_pipeline_job.py` and `tests/test_enrich_publish.py`. See Tests.
- `docs/pipeline_day.md`: the runbook. See Docs & terminology.

## Changed

### Spark job

- `spark/job.py`: the shell becomes the full job.
  - New dataclasses `Validated`, `Transformed`, `Joined` and `RunResult` (frozen), and `CANDIDATE_COLUMNS`. Types are now `SparkSession` and `PipelineConfig` instead of `Any`. `__init__` stores `self.rules = rules_version(config)`.
  - `read()`: a missing required file raises `QualityGateFailed("required source missing: ...")` before Spark reads anything. Reads with the Class 11 readers (`read_cases_csv`, `read_notes_json`, `read_shipments_csv`, `read_cases_history`), cached. History only when configured.
  - `validate()`: the Class 11 judge (`judge_cases`, `judge_notes`, `judge_shipments`). History is judged as `cases_2024.parquet`. A history `case_id` that is also in `cases.csv` is quarantined as `DUPLICATE` with "case_id ... is also in cases.csv; cases.csv wins". Counts input, accepted and quarantined per source. All rejected rows go into one DataFrame.
  - `transform()`: unions cases and history, applies `with_attention(cases, as_of)`, `aggregate_notes` and `shipment_facts`, and counts orphan notes.
  - `join()`: counts rows before, after the notes join and after the full join, then applies `join_facts` and `with_clearance`.
  - `quality_check()`: measures with Spark (flagged non-historical cases, those with a shipment, those stale), calls `evaluate_checks`, and returns the report: ids, `as_of`, `rules_version`, outcome, sources, a funnel (`cases`, `flagged`, `historical_not_scoped`, `no_note`, `short_note`, `held_stale_shipment`, `cleared`, `cap`, `written`, `left_out_by_cap`), checks and `model_calls_made: 0`.
  - `write()`: a HALTED run writes only `quarantine/` and `quality_report.json` into `halted/`, with no manifest, and leaves `current/` alone. Otherwise it writes into `.staging-<attempt id>`: quarantine (with `batch_id`), `curated/cases` (without `note_text`), `curated/notes`, `curated/shipments`, `review_candidates` (CLEARED only, `days_overdue` desc then `case_id`, at most `max_candidates`), `quality_report.json`, then `manifest.json` last (with `spark_version`, table facts and `model_calls_made: 0`), then `replace_current`.
  - `run()`: records `started` and `finished` (with the outcome) in `attempts.jsonl`. On `QualityGateFailed` it records HALTED and re-raises. Returns a `RunResult`.
  - New `print_report()` and `main()` with `--data`, `--history`, `--no-history`, `--out`, `--as-of`, `--max-quarantine-share` and `--max-candidates`. Exit 2 when halted, else 0.
- `legacy.py`: `LEGACY_STATUS_MAP` gains `"LOST": "CANCELLED"`. Before, `LOST` passed through unchanged, which the `map_legacy_status` docstring says makes the judge reject it. The map is used by `spark/readers.py` and (through `map_legacy_status`) `spark/parity.py`, and it is part of `rules_version`.

### Operator view

- `operator_view.py`: a new "Pipeline Day (Class 12)" section. Existing functions are unchanged.
  - `find_pipeline_runs(root)`: `<root>/pipeline/*/current` folders that have a manifest, newest first.
  - `load_pipeline_run(run)`: manifest, quality report, and the optional `ai/ai_report.json`, `publish.json` and `ai/operator_rows.json`.
  - `suggestions_visible(run)`: true only when the publish gate published suggestions.
  - `pipeline_headline(run)`: lines for batch, attempt, date and outcome; facts counts; checks and warnings; suggestions by status (marked "SIMULATED model"); calls against the cap and cache reuse; latency, tokens and cost; review share; the publish line.
  - `shown_rows(run)`: a held run hides `status`, `issue_family`, `evidence_span`, `review` and `review_reason`.
- `app/streamlit_app.py`: a sidebar "View" radio with "Intake batches" and "Pipeline run". The pipeline view picks a run, prints the headline, shows a PUBLISHED, HELD or not-run banner, and four tabs: Candidates (`shown_rows`), Quality checks, Publish gate, and Review queue (HUMAN_REVIEW rows, only when suggestions are visible). The intake view is unchanged.

### Tests

- `tests/test_spark_boundary.py`. See Tests.

### Project

- `pyproject.toml`: version 0.11.0. Dependencies unchanged.
- `README.md`: a new "Pipeline Day (Class 12)" section. See Docs & terminology.
- `config/*.toml`, `requirements.txt`, `data/`, `fixtures/`, `golden/`, `.github/` and `sample_output/` are unchanged.

## Removed

- Nothing. The `NotImplementedError` stubs in `spark/job.py` are replaced by real stages.

## Behaviour changes / outputs

- New commands: `python -m meridian_workbench.pipeline_day` (exit 0, or 2 when halted), `python -m meridian_workbench.spark.job` (0 or 2), `python -m meridian_workbench.spark.rerun_check` (0 if idempotent, else 1), `python -m meridian_workbench.enrich --run ...` (0) and `python -m meridian_workbench.publish --run ...` (0 PUBLISHED, 3 HELD).
- New output tree under `outputs/pipeline/<batch id>/` (`[outputs] root` in `config/pipeline.toml`): `attempts.jsonl`, `suggestion_cache.json`, `current/` (`manifest.json`, `quality_report.json`, `curated/{cases,notes,shipments}/`, `quarantine/`, `review_candidates/`, `ai/`, `publish.json`) and, only after a block failure, `halted/`.
- `docs/pipeline_day.md` says the quality report holds 14 checks.
- Figures pinned in `tests/test_pipeline_job.py` for `fixtures/batch_b12` with as-of 2025-03-10: outcome PASSED; `cases.csv` 402 in / 390 accepted / 12 quarantined, `cases_2024.parquet` 2000 / 1974 / 26, `notes.json` 311 / 309 / 2, `shipments.csv` 362 / 354 / 8; 2,364 curated cases; 3 history rows lose to `cases.csv`; 116 review candidates; 24 cases held for a stale shipment. With a cap of 10, 106 are left out. Without history, 390 curated cases.
- The Spark job makes no model call (`model_calls_made: 0` in the report and the manifest). A halted job stops the whole day before the AI step.
- A HELD run still publishes the facts. The operator screen hides the suggestion columns and the review queue.
- The `LOST` mapping changes how history rows with that code are judged wherever the map is used (the Spark readers and parity). No README or doc states what this does to `outputs/spark/` counts.
- The intake run (`python -m meridian_workbench`) does not import any changed module (`legacy.py`, `operator_view.py` and `spark/job.py` are imported only by the Spark package, the app, `pipeline_day.py` and tests). Neither README states before/after fingerprints for this class.

## Tests

- `tests/test_pipeline_job.py` (new; 24 test functions, 29 cases with parametrization; 8 `unit` with no Spark, 16 `spark` using the shared `spark` fixture):
  - Declared inputs and ids: every source has a grain and keys; the batch id changes with the date or a file's bytes; attempt ids count up and a crashed attempt counts; `rules_version` changes with `max_candidates` while the batch id stays.
  - Quality decisions: a clean run passes; six block failures each halt (quarantine share, reconciliation, empty source, case grain, join amplification, missing source); warnings do not halt.
  - Joins: notes become one row per case with a `note_id` tie-break; a raw notes join turns 3 cases into 5 rows and the aggregated one does not; a case without note or shipment survives the LEFT join with the right flags.
  - A whole run on the Class 12 batch: the counts above; read-back with `verify_run` (5 tables + 4 sources); no `.staging` folder left; one row per `case_id` across both case files; candidates are cleared, capped and ordered; a smaller cap keeps the oldest problems; a rerun is idempotent (`A-001`, `A-002`, only `current/` left); a changed rule changes the candidate hash and rules version but not the cases hash; a halt writes evidence and leaves the last good run alone; a missing source stops before Spark reads; the job runs without history.
  - `content_hash` ignores file names and row order; a deleted input row fails `reconcile cases.csv`; STALE means older than 14 days.
- `tests/test_enrich_publish.py` (new; 18 test functions, 21 cases; all `unit`; no Spark). A small finished run is built by hand with pyarrow, and a fake model `reply_for` answers by note id:
  - An unfinished or changed run is refused; candidates are read oldest first.
  - Every status is kept and the unhappy ones go to `review_queue.csv`; facts are untouched; the cap limits calls (2 made, 4 skipped); a second run reuses OK and abstained answers and asks again only about the failures; a too-short note is never sent; review reasons do not repeat "reply".
  - The stand-in model in `batch_model.py` misbehaves on the same notes every time and quotes only from the note.
  - The gate publishes when every line passes; one failed held-out measure holds the run; a halted, costly or review-heavy run is held; the held-out set passes with the stand-in and is held when it drifts.
  - The operator view: a held run shows facts and hides suggestions; the headline has quality, latency, tokens, cost and review; the Streamlit page shows a pipeline run (`AppTest`; skipped if Streamlit is not installed).
- `tests/test_spark_boundary.py` (changed): `FORBIDDEN` adds `enrich`, `publish`, `batch_model`, `pipeline_day`, `ai_client` and `simulated`. New `test_the_steps_after_spark_never_reach_pyspark`, parametrized over `enrich.py`, `publish.py`, `operator_view.py`, `run_files.py` and `batch_model.py` (5 cases). The existing `test_a_spark_module_imports_no_model_code` also picks up the four new Spark files.
- Counts: both READMEs say `355 passed, 1 xfailed` and `Success: no issues found in 95 source files`. The Final README did not update this line. By reading the source (not running it), the class adds about 59 test cases: 29 + 21 + 5 + 4.

## Docs & terminology

- `docs/pipeline_day.md` (new): the one command and stage order; what a run leaves behind; operating steps for exit 0 (PUBLISHED), 2 (HALTED) and 3 (HELD); reruns are safe (same batch id, new attempt id, same hashes, cached suggestions); a hash change with the same batch id is explained by `rules_version`; facts-only is the fallback, and rollback means pointing readers at the previous batch folder; the model, latency, tokens and prices are simulated or dated teaching values.
- `README.md`: new "Pipeline Day (Class 12)" section that points to `docs/pipeline_day.md`. The "Project layout" list does not name the new modules.
- `docs/terminology.md`: 12 new rows: Pipeline job, Declared contract, Grain, Batch id and attempt id, Tie-break, Join amplification, Quality gate, Quarantine, Idempotent run, Content hash, Rules version, Publish gate.

## Teaching scratch scripts (`TeachingScripts/scratch/`)

These sit outside `meridian_workbench/`. The `sN_` numbers line up with the section numbers in the starter's `job.py` stubs.

- `prove.py`: runs the tests, the evaluation and the intake run, prints a short fingerprint of each trusted output, and compares with `scratch/before.txt`.
- `s1_gaps.py`: what the Class 11 slice leaves open on the Class 12 batch, read with pyarrow only: repeated `case_id`, candidates with a scan older than 14 days, and whether the manifest has a batch or attempt id.
- `s2_declare.py`: prints everything the job declares before Spark starts.
- `s3_stages.py`: runs only `read` and `validate` and shows what they hand on, then removes `notes.json` to show the halt.
- `s4_amplify.py`: the same LEFT join with and without aggregating notes first.
- `s4_ties.py`: the same top-N with and without a `case_id` tie-break under 1, 3 and 7 partitions.
- `s5_report.py`: prints a quality report's checks and funnel as a table.
- `s6_break_append.py`: what append-mode writes do on a rerun, against the staged swap.
- `s6_readback.py`: reads a finished run back with pyarrow only and reconciles it to the inputs.
- `s8_lost_rows.py`: lists history rows with a status code the map does not know yet (`LOST`).

## Notes

- On Google Drive the Class 12 "starter" and "final" links were swapped; the folders here were placed by content (Starter is 0.10.0 without `pipeline_day.py`, Final is 0.11.0 with it).
- `pipeline_day.py` never exits 3. It returns 0 after `publish_run` whatever the decision, but `docs/pipeline_day.md` lists "Exit 3 (HELD)" as an operating step. Only `publish.py` returns 3.
- A missing required source raises in `read()` before anything is written, so there is no `halted/` folder; only `attempts.jsonl` records HALTED. The runbook says the evidence for exit 2 is in `halted/`. Also, `quality_check()` hard-codes `"missing_sources": []`, so the "required sources" check in a written report always passes.
- The `evaluate_checks` docstring in `spark/quality.py` points to `job.CasePipelineJob.measure`, which does not exist. The measuring happens in `quality_check()`.
- `test_stale_scans_are_older_than_the_limit` ends with `assert F is not None`, which only keeps the `F` import in use.
- In `CasePipelineJob.validate()`, the third item of each `by_source` tuple is never used.
- `CASE_GRAIN` and `IDENTIFIERS` in `job_config.py` are used only by `s2_declare.py`, not by `src/` or `tests/`.
- `pick_output_dir` picks `outputs/` only when `outputs/batches/` has content, otherwise `sample_output/`, which has no `pipeline/` folder. So, from the code, the "Pipeline run" view shows nothing after a `pipeline_day` run alone unless an intake batch exists or `MERIDIAN_OUTPUT_DIR` is set. The page test sets `MERIDIAN_OUTPUT_DIR`.
- `docs/pipeline_day.md` lists the `ai/` files without `operator_rows.json`, which `enrich.py` writes and the operator view reads.
- There is no `s7` scratch script. `prove.py` fingerprints only the intake outputs (`outputs/evaluation_report.json`, `outputs/batches/`), not `outputs/pipeline/`.
- Neither tree contains `.venv`, caches, `outputs/` or `.DS_Store`. No file in Final looks accidental.
