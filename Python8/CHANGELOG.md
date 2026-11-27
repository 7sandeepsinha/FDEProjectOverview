# Class 8 change log

**Version:** 0.6.0 → 0.7.0
**Starter:** `Python8/StarterCode/meridian_workbench` · **Final:** `Python8/FinalCde/meridian_workbench`

**Theme:** Large exports. Measure first, then stream so memory stays controlled, then bound model use and show the cost. Trusted outputs do not change: the three fingerprints on the sample batch are the same as before.

The starter already contained `bench.py`, `make_export.py`, `demo_model.py` and `config/prices.toml`. The changes below are what the class adds.

## Added
- `src/meridian_workbench/streams.py`: `batched(items, size)` handles a stream in small groups and rejects a bad size.
- `src/meridian_workbench/eligibility.py`: `skip_reason(note, min_words)` skips a note that is too short before any model call, with a fixed abstain answer (`SKIPPED_SHORT`).
- `src/meridian_workbench/cost.py`: `PriceTable`, `load_prices`, `token_cost` and `build_cost_report`. It reports cost per processed case and cost per usable suggestion (only status OK counts). Prices come from `config/prices.toml` and are a dated teaching assumption, not a quote.
- `src/meridian_workbench/compare.py`: `python -m meridian_workbench.compare` scores a rule-only strategy and AI-assisted strategies on the same golden set, with calls, tokens and cost beside quality.
- `docs/measuring.md`: how to measure a run (time, memory and profile in separate runs) and what to write down.
- `tests/test_streaming.py` (8 tests) and `tests/test_cost_controls.py` (16 tests).
- `scratch/demoCostEst.py` and `scratch/demoModelCall.py`. The starter's scratch exports and `notes/` were removed.

## Changed
- Streaming:
  - `fileio.py`: `iter_csv_dicts` yields one row at a time. `read_csv_dicts` is now the list version of it. `write_json_array` writes a JSON array one item at a time with the same bytes as `json.dumps(..., indent=2, sort_keys=True)`, and leaves the old file untouched if the stream fails halfway.
  - `loaders.py`: new `iter_csv_rows`, `iter_cases` and `flat` (a fast replacement for `dataclasses.asdict`). `load_cases` and `read_csv_rows` stay as list versions for small files and tests.
  - `reconcile.py`: `iter_unique_cases` yields unique cases and remembers only each `case_id`. `apply_duplicate_policy` is now its list version.
  - `context.py`: `iter_contexts` yields one context at a time. `build_contexts` is its list version.
  - `pipeline.py`: pass one counts, quarantines and checks the gates without holding any case or calling a model. `Intake` keeps `cases_path` and `duplicate_policy` and re-reads cases with `iter_cases()`. Pass two writes each result straight into `attention_report.json`, saving the cache every `batch_size` cases, and writes `cost_report.json`.
- Cost control, in live mode only (recorded runs ignore these):
  - `ai_client.py`: `cache_key` reuses an answer only when the note id, prompt hash, model, prompt version and `max_tokens` all match, so the cache holds no note text. `SuggestionCache` is read once and written in batches. `CallBudget` caps calls per run.
  - `config.py` and `config/settings.toml`: new `max_calls_per_run` (200), `min_note_words` (3) and `[run] batch_size` (500). 0 switches a control off.
- `measure.py`: rewritten with types and a `Measurement` dataclass. Time and memory are measured in separate runs, because `tracemalloc` slows code.
- `tests/test_contracts.py`: a regression test pins the ID width at four to seven digits (the contract already allowed this in the starter), so a 20,000-row export is not quarantined.
- `tests/conftest.py`: `settings_for` starts with the cost controls off, so older tests keep their meaning.
- `pyproject.toml`: version 0.7.0. `README.md` has a "Large exports" section. The expected result is now `187 passed, 1 xfailed`.
- `scratch/demo.py` was updated.
