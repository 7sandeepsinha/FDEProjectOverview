# Class 4 change log — When the Data Fights Back

**Version:** 0.2.0 → 0.3.0
**Starter:** `Python4/StarterFiles` · **Final:** `Python4/FinalFiles`

**Theme:** Make the Workbench survive bad data, missing files, a failing model and reruns, without losing a row or inventing an answer. Every source row is now parsed defensively. It is either accepted, or quarantined with a category, a reason and its raw text, and each file keeps books that must balance. Batch checks run before any model call: required files, the duplicate policy, a 5% quality gate and reconciliation. A failed check halts the run with `HALTED:` and exit code 2. Each batch gets a stable ID from its input bytes, date and rules, and each run gets its own attempt ID. A finished batch is reused on a rerun, with no new model calls. Model calls get bounded retry with backoff and jitter, for transient errors only. Four suggestion statuses (`OK`, `ABSTAINED`, `INVALID_REPLY`, `UNAVAILABLE`) replace the Class 3 fallback to recorded answers, and good replies are cached. The eight failure-path test stubs in the starter are filled in, and the golden set grows from 10 to 12 items. A recorded run still flags the same 4 of 7 cases with the same issue families. Only the printed format and the output folder change.

The starter already had several things Class 4 uses, all unchanged: the `unit_value` column in `data/inventory.csv`, `fixtures/cases_failure.csv` (8 rows with 4 planted faults), `docs/incident_update_template.md`, `golden/extra_cases.json` (G-11 and G-12), recorded responses for `GN-11` and `GN-12`, and `tests/conftest.py` with the `settings_for` and `data_dir` fixtures. It also had the eight test stubs. In the starter, no code read `unit_value`, the failure fixture, the template or `extra_cases.json`. The `GN-11` and `GN-12` responses were reached only by the test that loops over every recorded response.

Paths below are relative to `StarterFiles/` or `FinalFiles/`. The exception is the in-class demo files, which are relative to `Python4/`.

## Added

### Source modules (`src/meridian_workbench/`)

- `errors.py`: the intake vocabulary. `IntakeError(Exception)` is the base, with `MalformedRecord`, `RuleFailure`, `MissingSource`, `UnreadableSource`, `QualityGateFailed` and `ReconciliationError`. Each class body is only a docstring that names its outcome. For example, `MalformedRecord` quarantines one record, and `MissingSource` stops the whole run. The starter folder has a copy typed live in class, with a typo (see Notes).
- `parsing.py`: parsers that accept a value only when its meaning is certain. Each one raises `MalformedRecord` with a plain reason.
  - `require_text(raw, field)`: the value must exist and not be blank. Surrounding spaces are removed. Otherwise the reason is `<field> is empty`.
  - `parse_date(raw, field="promised_date")`: it checks the shape `^\d{4}-\d{2}-\d{2}$` first (`is not YYYY-MM-DD`), then calls `date.fromisoformat` (`is not a real calendar date`, raised `from error`).
  - `parse_units(raw, field="units_on_hand")`: digits only (`is not a whole number of zero or more`).
  - `parse_amount(raw, field="unit_value")`: `^\d+\.\d{2}$`, returned as a `Decimal`. Otherwise the reason is `must look like 19.99 (two decimal places, no commas)`. It also has `InvalidOperation` and `is_finite()` checks. A comment calls these "belt and braces" behind the shape check.
  - `parse_status(raw, field="order_status")`: trims spaces but keeps case. The reason lists the allowed `OrderStatus` values.
- `reconcile.py`: checks on the whole batch.
  - `REQUIRED_SOURCES = ("cases.csv", "notes.json", "shipments.csv", "inventory.csv")` and `DUPLICATE_POLICIES = ("first_wins", "reject_batch")`.
  - `require_sources(data_dir)`: checks every file before reading any of them, and names all the missing ones in one `MissingSource` (`required source(s) missing from <dir>: ...`).
  - `apply_duplicate_policy(rows, ledger, policy)`: a `case_id` must appear once. `first_wins` keeps the first row and quarantines later rows as `DUPLICATE` (`case_id C-3004 already appears on row 5; first_wins keeps that row`). `reject_batch` raises `RuleFailure` naming both rows. An unknown policy raises `ValueError`. It sets `ledger.accepted` to the kept count.
  - `check_quality(ledger, max_share)`: an empty file raises `QualityGateFailed` ("an empty file is a problem, not a quiet success"). So does a quarantined share above the limit (`cases.csv: 4 of 8 rows (50%) were quarantined; the limit is 5%`).
  - `reconcile(ledger)`: `accepted + quarantined` must equal `input_rows`. If not, it raises `ReconciliationError` with the difference. The docstring calls that a bug in our code.
- `batch.py`: batch identity and safe output.
  - `batch_id_for(files, batch_date, rules_text)`: SHA-256 over the date, the rules text, then each file's name and bytes, sorted by name and separated by `\0`. It returns `"B-"` plus 12 hex characters.
  - `new_attempt_id()`: a `uuid4` string for each run.
  - `write_json_atomic(path, data)`: writes `<name>.tmp` with `indent=2, sort_keys=True`, then calls `os.replace`.
  - `write_quarantine(rejected, path)`: a CSV with columns `source,row_number,category,reason,raw`, sorted by source and row. It is also written through a `.tmp` file.
  - `log_attempt(out_dir, attempt_id, outcome)`: appends `<UTC time>  <attempt id>  <outcome>` to `attempts.log`.
- `retry.py`: bounded retry.
  - `RETRYABLE = (LlmTimeout, LlmRateLimited, LlmServerError)`.
  - `backoff_delay(attempt, base, cap, rng)`: full jitter. The wait is a random number from 0 to `min(cap, base * 2 ** (attempt - 1))`.
  - `call_with_retry(operation, *, max_attempts, base, cap, rng, sleep=time.sleep)`: retries only `RETRYABLE` errors, and prints one line per retry. After the last attempt it re-raises the original error. Any other error passes through at once. `max_attempts < 1` raises `ValueError`.

### Tests (`tests/`)

- `test_parsing.py` and `test_retry.py`. See [Tests](#tests).

### Config

- `config/settings.toml`: new `[intake]` section with `duplicate_policy = "first_wins"` and `max_quarantine_share = 0.05`. New `[retry]` section with `max_attempts = 3`, `base_seconds = 0.5` and `cap_seconds = 8.0`. Each setting has a comment.
- `.env.example`: new commented line `# MERIDIAN_DATA_DIR=data`.

## Changed

### Domain (`domain.py`)

- Docstring: "Facts, evidence, decisions and suggestions are different types."
- New `RejectCategory` (StrEnum): `MALFORMED`, `RULE_FAILURE`, `DUPLICATE`, `MISSING_SOURCE`.
- New `SuggestionStatus` (StrEnum): `OK`, `ABSTAINED`, `INVALID_REPLY`, `UNAVAILABLE`. Each has a one-line comment.
- `RejectedRecord` gets a docstring and a new `category: RejectCategory` field, placed between `row_number` and `raw`.
- `CaseBatch(cases, rejected)` is replaced by `Ledger(source, input_rows=0, accepted=0, rejected=[])`, "the books for one source file". `Ledger.reject(row_number, category, raw, reason)` appends a `RejectedRecord`.
- `InventoryInfo` gets `unit_value: Decimal`.
- `CallMetadata`: the `mode` comment now says `"recorded"`, `"live"` or `"cached"` (it was `"recorded_fallback"`). `fallback_reason` is renamed to `detail`.
- `CaseSuggestion`: new `status: SuggestionStatus = OK`. `abstained` and `abstain_reason` are replaced by one `reason` field ("why the status is not OK").

### Loading (`loaders.py`)

- Docstring: "Every row is accepted, or quarantined with a reason."
- New `read_csv_rows(path)` returns `(line number, row)` pairs. The first data row is line 2.
- `load_cases(path)` now returns `(list[(row_number, SupportCase)], Ledger)`. It reads fields with `row.get` and the `parsing.py` parsers, and catches only `MalformedRecord`. The raw text is `str(dict(row))`. The starter caught `ValueError` and put Python's own message in the reason.
- `load_notes(path)` now returns `(notes, Ledger)`. Bad JSON, or JSON that is not a list, raises `UnreadableSource`. An item that is not an object, or has a blank `note_id`, `case_id` or `text`, is quarantined as `MALFORMED`. Its row number is its position (starting at 1), and its raw text is `json.dumps(item)`.
- `load_shipments(path)` and `load_inventory(path)` now return `(dict, Ledger)` and check every field. A repeated `order_id` is quarantined as `DUPLICATE`, and the first row is kept. This does not follow `duplicate_policy`. `load_inventory` reads `unit_value` with `parse_amount`.
- Every loader counts `input_rows` before it parses a row, so a broken row is still counted.

### Model boundary (`llm_client.py`, `ai_client.py`)

- `llm_client.py`:
  - New errors `LlmTimeout`, `LlmRateLimited` and `LlmServerError`, each marked "Retryable" in its docstring. `MissingApiKeyError` ("never retried") and `LlmCallFailed` ("Not retried") get docstrings.
  - `call_model`: `max_retries` changes from 1 to 0, with the comment "our own retry in retry.py decides". SDK errors are mapped in order. `APITimeoutError` becomes `LlmTimeout("no reply within the timeout")` and is caught first, because a timeout is also an `APIError`. `RateLimitError` becomes `LlmRateLimited("rate limit reached (429)")`. `InternalServerError` becomes `LlmServerError("server error (<status>)")`. Any other `APIError` becomes `LlmCallFailed(<type name>)`.
- `ai_client.py`:
  - The module docstring adds: "Every outcome ends in one SuggestionStatus. A missing answer is never replaced by an invented one."
  - `parse_reply` and `suggestion_from_data` are replaced by `interpret_reply(text, case_id, note, meta)` and a helper `_status(...)`. `_status` always sets `review_required=True`. The checks run in this order:
    - not JSON → `INVALID_REPLY` ("the reply was not valid JSON")
    - not an object, or no `issue_family` key → `INVALID_REPLY`
    - `issue_family` is `null` → `ABSTAINED`, with `abstain_reason` or "the note does not say what the problem is"
    - unknown family → `INVALID_REPLY`
    - `summary` is not text → `INVALID_REPLY`
    - `evidence_span` is not text or `null` → `INVALID_REPLY`
    - otherwise → `OK`. A missing span adds the warning "no evidence_span was quoted", and a span not found in the note adds "evidence_span does not appear in the note". Any warning forces review.
  - `read_recorded(case_id, note, settings)` loses its `mode` and `fallback_reason` parameters. A recorded answer now goes through `interpret_reply(json.dumps(data), ...)`. The comment says this keeps recorded and live answers from drifting apart. A note with no recorded response is `ABSTAINED` ("no recorded response exists for this note").
  - New `load_cache(path)`. A missing file is an empty cache, and bad JSON raises `RuleFailure`.
  - New `_unavailable(...)` builds an `UNAVAILABLE` suggestion with meta mode `live` and finish reason `unavailable`.
  - `get_suggestion(case_id, note, settings, caller=call_model, sleep=time.sleep)`. In recorded mode it returns `read_recorded`. In live mode it looks up `note_id:model:prompt_version` in the cache. A hit returns meta mode `cached` with detail "reused from an earlier successful run". A miss calls `call_with_retry` with the `retry_*` settings and `random.Random()`. An `LlmTimeout` becomes `UNAVAILABLE` "model timed out after N attempts". An `LlmRateLimited` becomes "rate limited after N attempts". Any other `LlmError` becomes `UNAVAILABLE` with its message. Only `OK` and `ABSTAINED` replies are saved, through `write_json_atomic`.
  - `build_prompt` is unchanged.

### Pipeline (`pipeline.py`, `__main__.py`)

- `run(settings)` is replaced by these parts:
  - `Intake` (frozen dataclass): `cases`, `notes`, `shipments`, `inventory`, `ledgers`, `rejected`.
  - `run_intake(data_dir, settings, out_dir)`. Its docstring gives the order: files, rows, duplicates, quarantine, gate, books. It calls `require_sources`, the four loaders, then `apply_duplicate_policy`. It writes `quarantine.csv` ("written before any gate can halt the run"). Then it runs `check_quality` and `reconcile` on each ledger.
  - `process_cases(intake, settings, caller)`: the same per-case loop as the starter's `run` (the latest note wins), now passing `caller` on.
  - `build_summary(...)`. Its keys are `batch_id`, `batch_date`, `attempt_id`, `duplicate_policy` and `files` (input, accepted and quarantined counts per file). Then `cases_total`, `flagged` (each with a short suggestion of `status`, `mode`, `issue_family`, `review_required` and `reason`) and `rejected` (source, row, category and reason).
  - `run_batch(data_dir, settings, caller=call_model)`:
    - It calls `require_sources`, then builds the batch ID from the four files, the batch date and `json.dumps` of five rules: `ai_mode`, `model`, `prompt_version`, `duplicate_policy` and `max_quarantine_share`.
    - The output folder is `outputs/batches/<batch id>/`. If `summary.json` is there, it logs "reused finished batch; no work repeated" and returns the stored summary.
    - Otherwise it runs intake and the cases. It checks that the result count equals the accepted cases (`ReconciliationError`). On any `IntakeError` it logs `halted: <problem>` and re-raises.
    - It writes `attention_report.json`, then `summary.json` last, then logs `completed`.
- `main()` now returns an `int`. It catches `IntakeError`, prints `HALTED: <problem>` to stderr and returns 2. Otherwise it prints the `REJECTED` lines, one ledger line per file, the flagged cases, the count and `batch <id> (attempt <id>)`, and returns 0.
- `__main__.py`: `main()` becomes `sys.exit(main())`, so the exit code reaches the shell.

### Settings (`config.py`, `config/settings.toml`, `.env.example`)

- `Settings` gets `duplicate_policy`, `max_quarantine_share`, `retry_max_attempts`, `retry_base_seconds` and `retry_cap_seconds`. A new `cache_path` property gives `output_dir / "suggestion_cache.json"`.
- New `_path_from(override, configured)`. `data_dir` comes from `MERIDIAN_DATA_DIR` when it is set, and from `[paths] data_dir` otherwise.
- `load_settings()` reads `[intake]` and `[retry]`. It raises `ValueError` if `duplicate_policy` is not in `reconcile.DUPLICATE_POLICIES`. `config.py` now imports `reconcile`.
- `config/settings.toml`: the new sections (see Added). The file no longer ends with a newline.
- `.env.example`: the API key comment changes from "Placeholder for Class 3. Not used yet." to "Needed only when MERIDIAN_AI_MODE=live. Never commit a real key."

### Reporting (`results.py`, `golden.py`)

- `results.suggestion_to_dict` writes `status` as text. The dict now has `status` and `reason` instead of `abstained` and `abstain_reason`, and its `meta` has `detail` instead of `fallback_reason`.
- `golden.main` (`run`): each line now shows `<status> <family>` instead of `<family or ABSTAINED>`.

### Golden set data (`golden/`)

- `golden_set.json`: G-11 (`AMBIGUOUS`, `CARRIER_DELAY` or `FAILED_DELIVERY_ATTEMPT`) and G-12 (`INSUFFICIENT`, should abstain) are added at the end. They are the same as the two items in `extra_cases.json`. The set grows from 10 to 12 items.
- `scoring_baseline.csv`: blank rows for G-11 and G-12.

### Project files

- `pyproject.toml`: `version` 0.2.0 → 0.3.0. Nothing else changed. `requirements.txt` and `.gitignore` are unchanged.
- `README.md`:
  - The intro adds "It checks every row, sets aside the rows it cannot use with a reason".
  - The expected output has the four ledger lines, the new `ABSTAINED - ...` line and `batch B-1bf9b12a0999 (attempt ...)`.
  - New sections: a table of the four batch files, "When the run halts", and "Duplicates, batches and reruns".
  - The settings section adds `MERIDIAN_DATA_DIR`.
  - The live-model section explains retries, `UNAVAILABLE`, `INVALID_REPLY`, `ABSTAINED` and the cache, and drops the `recorded_fallback` text.
  - The golden set count goes from 10 to 12, and the project layout has one line per new module.
  - The check line changes from `26 passed` to `46 passed` and `Success: no issues found in 27 source files`.

## Removed

- No project file was removed. `scratch_keywords.py` is only in the starter, because the lecture's last step deletes it (see In-class demo files).
- Code that was removed or replaced:
  - `domain.CaseBatch` (replaced by `Ledger`), `CaseSuggestion.abstained` and `abstain_reason` (replaced by `status` and `reason`), and `CallMetadata.fallback_reason` (renamed to `detail`).
  - `ai_client.parse_reply` and `ai_client.suggestion_from_data` (replaced by `interpret_reply`).
  - The fallback to recorded answers when a live call fails, and the `recorded_fallback` mode.
  - `pipeline.run`, with its two bare `assert` checks.
  - The `if __name__ == "__main__": main()` block at the end of `pipeline.py`.
  - The top-level `outputs/attention_report.json` output.
  - The `live_settings()` helper in `tests/test_ai_client.py`.

## Behaviour changes / outputs

- **Console output.** A default run now prints one ledger line per file first, for example `cases.csv: input 7, accepted 7, quarantined 0, reconciled yes`. It ends with `batch <id> (attempt <uuid>)`. The flagged cases and `4 of 7 cases need attention` are the same as before. A non-OK suggestion prints `<STATUS> - <reason>`, so C-1005 now shows `ABSTAINED - The note refers to an earlier message and says nothing about the issue.` instead of `ABSTAINED, review_required=True`. Quarantined rows print as `REJECTED <file> row <n> (<category>): <reason>`, before the ledger lines.
- **Output files moved.** The starter wrote `outputs/attention_report.json`. The final writes `attention_report.json`, `quarantine.csv`, `summary.json` and `attempts.log` under `outputs/batches/<batch id>/`. JSON is written with sorted keys, through a `.tmp` file and `os.replace`. Live mode also writes `outputs/suggestion_cache.json`.
- **Bad input halts cleanly.** On the failure fixture, the starter printed raw Python messages (`'RETURNED' is not a valid OrderStatus`, `day is out of range for month`), then failed with a bare `AssertionError` and exit code 1 (captured in `class4-demo-guide.html`). The final prints `HALTED: cases.csv: 4 of 8 rows (50%) were quarantined; the limit is 5%` to stderr and exits with 2. Every `IntakeError` halts the same way.
- **The 5% gate is strict for small files.** With the 7 sample cases, one quarantined row is 14%, so it halts the run. The lecture page makes the same point for 8 rows ("even one bad row is 12%").
- **Parsing is stricter.**
  - `20250307` is now refused. The lecture page notes that Python 3.11's `fromisoformat` accepts this compact form, so the starter took it.
  - Spaces around every field are trimmed, and blank or missing fields are quarantined.
  - Shipment and inventory rows are now checked. In the starter, a bad date or count there raised an uncaught `ValueError`, and a repeated `order_id` silently kept the last row. The final keeps the first row and quarantines the rest.
- **Duplicate case IDs.** The starter accepted both `C-3004` rows. The final quarantines the second as `DUPLICATE` (`first_wins`), or halts with `RuleFailure` (`reject_batch`).
- **Reruns repeat no work.** A second run on the same inputs makes no model calls and prints the same output, including the attempt ID of the first run. It adds a "reused" line to `attempts.log`. A change to any input byte, the batch date or one of the five rules gives a new batch folder. Recorded and live runs of the same files get different IDs.
- **Live failures are honest.** In the starter, any `LlmError` returned the recorded answer with mode `recorded_fallback`. In the final, it gives `UNAVAILABLE` with a reason and mode `live`. The demo guide's run with no key shows `suggestion (live): UNAVAILABLE - MERIDIAN_LLM_API_KEY is not set` for each of the three flagged cases with a note.
- **Retries.** Timeouts, 429s and 5xx errors are tried up to 3 times in total. Each retry prints `attempt N failed (<error>); waiting X.XXs` to stdout. The SDK's own retries are off (`max_retries` 1 → 0).
- **Replies are judged strictly.** An unknown family, a reply that is not JSON, a missing `issue_family` key, or a `summary` or `evidence_span` of the wrong type now gives `INVALID_REPLY`. The starter turned these into abstentions or warnings. Only `issue_family: null` means `ABSTAINED`, and an `abstained` key in a reply is now ignored. An `OK` reply with no `evidence_span` gets a warning and forced review.
- **Golden run.** `python -m meridian_workbench.golden run` now runs 12 items and shows the status first on each line (captured in the demo guide: G-11 `OK CARRIER_DELAY`, G-12 `ABSTAINED`).

## Tests

README before → after: `26 passed` and `Success: no issues found` → `46 passed` and `Success: no issues found in 27 source files`. `All checks passed!` is the same. The final count of 27 matches the 17 files in `src/` plus the 10 in `tests/`.

The starter has 34 test functions. 26 pass and 8 are stubs that fail on purpose (`assert False, "TODO (Section 8): ..."`). The final has 46 test functions and no parametrized tests. The 8 stubs are filled in, and 12 test functions are new (46 − 34). `tests/conftest.py` and `tests/test_rules.py` (3 tests) are unchanged.

- `tests/test_failures.py` (7 tests, all stubs before). Each stub's docstring stated a promise and what to assert, and the final bodies follow those docstrings. A helper, `write_cases(path, *rows)`, writes a small `cases.csv`.
  - `test_malformed_date_is_quarantined`: `07/03/2025` gives no accepted case and one `MALFORMED` record on row 2. The raw text keeps `07/03/2025`, and the reason says `YYYY-MM-DD`.
  - `test_impossible_date_is_quarantined`: `2025-02-30` is `MALFORMED`, with "not a real calendar date".
  - `test_duplicate_case_id_first_wins`: of two `C-1` rows, `first_wins` keeps `O-1`. `accepted` is 1, and the repeat is a `DUPLICATE` on row 3.
  - `test_missing_required_source_stops_run`: a folder with only `cases.csv` makes `require_sources` raise `MissingSource` naming `notes.json`.
  - `test_reconciliation_balances`: `fixtures/cases_failures.csv` with `first_wins` gives 8 in, 4 accepted and 4 quarantined, and `reconcile` passes. Setting `accepted = 3` raises `ReconciliationError` with "difference of 1". See Notes: this file name does not exist in `FinalFiles/`.
  - `test_timeout_is_unavailable_and_keeps_facts`: a caller that always raises `LlmTimeout` is called `retry_max_attempts` times. The result is `UNAVAILABLE` with no family and no summary. `build_result` still shows `SHIPPED` and `2025-03-07`.
  - `test_rate_limit_is_retried_then_unavailable`: a caller that always raises `LlmRateLimited` gives `UNAVAILABLE` with "rate limited". It makes 3 calls with 2 waits, and each wait is from 0 to `retry_cap_seconds`.
- `tests/test_rerun.py` (1 test, a stub before). `test_rerun_same_batch_does_not_duplicate` runs `run_batch` twice on a private copy of the data, with a fake caller that counts calls. The first run makes 3 calls and the second makes none. Both runs give the same `batch_id`. There is one batch folder, and `attempts.log` has 2 lines. The second line ends with "reused finished batch; no work repeated".
- `tests/test_parsing.py` (new, 4 tests).
  - `parse_date` refuses `20250307` and `07/03/2025`.
  - `parse_amount` accepts `19.99` and refuses `1.250`, `1,250.00`, `NaN`, `Infinity` and `-3.00`.
  - `parse_units` refuses `-3`, `1,000`, `2.5` and an empty value.
  - `parse_status` trims spaces but refuses `shipped`.
- `tests/test_retry.py` (new, 4 tests).
  - The wait stays between 0 and 8 s for attempts 1 to 10.
  - Two timeouts and then a success give 3 calls and 2 waits.
  - `MissingApiKeyError` and `MalformedRecord` are raised after one call, with no retry.
- `tests/test_ai_client.py` (10 → 13 tests). Live tests now use the `settings_for` fixture instead of `live_settings()`, so the cache file goes under `tmp_path`. They also pass `sleep=lambda s: None`. `fake_reply` can now count calls.
  - Renamed, with the opposite expectation:
    - `test_missing_key_falls_back_to_recorded` → `test_missing_key_is_unavailable_not_invented`.
    - `test_failed_call_falls_back_to_recorded` → `test_failed_call_is_unavailable_and_never_uses_recorded_answers`. The mode stays `live`.
    - `test_unreadable_reply_becomes_an_abstention_that_keeps_its_ids` → `test_unreadable_reply_is_invalid_and_keeps_its_ids`. The status is `INVALID_REPLY`.
  - `test_live_call_keeps_model_prompt_version_usage_and_finish_status` and `test_ungrounded_evidence_forces_review` now also check status `OK`. The ungrounded reply now has a `summary`, which `interpret_reply` requires.
  - New:
    - `test_unknown_family_is_invalid_not_guessed`: `WEATHER` gives `INVALID_REPLY`.
    - `test_successful_reply_is_reused_from_the_cache`: two requests make one model call, and the second is mode `cached`.
    - `test_failures_are_never_cached`: two failing requests make two calls, and no cache file exists.
- `tests/test_golden.py` (4 → 5 tests).
  - `test_golden_set_has_8_to_10_items_and_every_kind` → `test_golden_set_has_twelve_items_and_every_kind`. It now checks for exactly 12 items.
  - New `test_insufficient_note_abstains_in_recorded_mode`: G-12 gives `ABSTAINED`.
- `tests/test_domain.py` (5 tests): `test_batches_do_not_share_their_lists` → `test_ledgers_do_not_share_their_lists`.
- `tests/test_loading.py` (4 tests): the same tests, now unpacking `(rows, ledger)`. They also check `input_rows == 7`, that the notes ledger has no rejects, and that both bad rows in `cases_bad_rows.csv` are `MALFORMED`.

## Docs & terminology

- `docs/terminology.md`:
  - New rows: Ledger, Quarantine, Batch and Attempt. Each one points to its code (`Ledger`, `RejectedRecord` and `quarantine.csv`, `batch_id_for`, `new_attempt_id`).
  - The "Rejected record" row is removed. Quarantine replaces it.
  - The Suggestion row now says "It has a status" instead of "It is always labelled".
  - New rules 5 and 6: "Every source row is either accepted or quarantined with a reason", and an unavailable model gives `UNAVAILABLE`, never an invented answer.
- `README.md`: see Changed.
- `docs/incident_update_template.md` is unchanged. It was already in the starter and already uses batch IDs, `attempts.log`, quarantine counts and `UNAVAILABLE`. The final README now lists it under `docs/`. Stop 9 of the lecture builds an update from it.
- `class4-code/before-structure.txt` and `class4-code/after-structure.txt` list the two trees.

## In-class demo files

- `StarterFiles/scratch_keywords.py`: the try/except/else/finally drill. `check_row` on `C-3003` (`07/03/2025`, quarantined) and `C-3001` (accepted) shows that `finally` prints first. It was typed live, and the lecture's close step runs `rm -rf scratch scratch_keywords.py`.
- `StarterFiles/src/meridian_workbench/errors.py`: the exception family, typed live ("Type errors.py live" in `Demo.html`). See Notes.
- `exception_Demo.py`: a standalone demo with `divide_numbers` (try/except/else/finally), `parse_and_get_item` (catching several exceptions at once) and a custom `InsufficientFundsError` raised by `BankAccount.withdraw`. None of the three HTML pages mentions it.
- `Class 4_ When the Data Fights Back.html`: the learner page, in 9 stops with interactive drills, quick checks and commands for macOS/Linux and Windows.
- `Demo.html`: the slide deck with presenter notes and six quizzes.
- `class4-demo-guide.html`: the instructor runbook. It has outputs captured on 2 Nov 2026, three gotchas, a table of errors and fixes, and a file-by-file before → after table.
- `class4-code/`: another copy of the trees (`before/`, `after/`), the stored diff and the two structure files (see Notes).

## Notes

- **The final test suite fails as shipped.** `test_reconciliation_balances` loads `fixtures/cases_failures.csv`, but `FinalFiles/fixtures/` has only `cases_failure.csv` (no "s"). The starter stub, the lecture page and `Demo.html` all use the plural name. The demo guide records the result as "1 failed, 45 passed", with a `FileNotFoundError`. It gives the fix `cp fixtures/cases_failure.csv fixtures/cases_failures.csv`. The README's `46 passed` holds only after that copy, or in `class4-code/after/`.
- **The `class4-code` differences.**
  - `before/` vs `StarterFiles/` has three differences:
    - `before/` has `fixtures/cases_failures.csv`, byte for byte the same as `cases_failure.csv`. Both folders have `cases_failure.csv`.
    - `StarterFiles/` has `scratch_keywords.py`.
    - `StarterFiles/` has `src/meridian_workbench/errors.py`, which `before/` does not.
  - `after/` vs `FinalFiles/` has one difference: `after/` has the same extra `fixtures/cases_failures.csv`.
  - `class4-before-after.diff` covers the same 29 files and the same non-blank changed lines as a fresh `diff -ruN before after`. Only the hunk alignment around blank lines differs.
  - Both structure files list `cases_failures.csv` but not `cases_failure.csv`, though both folders hold both.
- **The starter's `errors.py` has a typo.** It was typed in class: its timestamp is 2 Nov, and the other starter files are from 28 Oct. Line 1 starts with `""The intake vocabulary...` (two quotes, not three), which is a syntax error. Nothing in the starter imports it, so pytest is not affected. But `mypy` (`files = ["src", "tests"]`) and `ruff check .` both read it. The final copy has the right quotes. The only other difference is whitespace on blank lines.
- **The starter README hides the stubs.** It says `26 passed`, but the demo guide's starter run is `8 failed, 26 passed`. The eight stubs also have no type annotations, and `pyproject.toml` sets `disallow_untyped_defs = true`, so the starter's "no issues found" mypy line would not hold either.
- **The README batch ID does not match the demo runs.** The README shows `batch B-1bf9b12a0999`. The lecture page and demo guide use `B-39eedeb6ed2c`. The guide says the script's IDs (`B-1bf9b12a0999` recorded, `B-5ab2e0c27bc3` live, `B-a729b8cd1811` halted) differ from what it got with these files (`B-39eedeb6ed2c`, `B-acfb33f827c8`, `B-c19d6dcccf73`). Not recomputed here.
- **"The attempt ID is different on every run" is not true for a reuse.** That is the README's wording. On a rerun of a finished batch, `run_batch` returns the stored `summary.json`, so `main()` prints the attempt ID of the run that finished. The new attempt appears only in `attempts.log`. The demo guide says the same.
- **The README says the quarantine file is written in more cases than it is.** The README says a missing file halts the run and "The quarantine file is still written". But `run_batch` calls `require_sources` before it computes the batch ID or makes the folder. So a missing file leaves no batch folder, no `quarantine.csv` and no line in `attempts.log`. The incident template asks for the attempt ID from `attempts.log`, which this halt does not produce. A broken `notes.json` (`UnreadableSource`) and `reject_batch` (`RuleFailure`) halt in `run_intake` before `write_quarantine` runs. The lecture page says this for `reject_batch`. Only the quality gate and reconciliation halt after the quarantine is written.
- **Duplicate cases do not keep the row as it was read.** Other quarantined rows keep `str(dict(row))`. A `DUPLICATE` case row keeps `f"{case_id},{order_id}"` (for example `C-3004,O-7005`), rebuilt from the parsed case. The lecture page says the quarantine keeps the row as it was read.
- **A 529 "overloaded" error is not retried.** The lecture page lists this as a known issue. In `anthropic` 1.15.0 (installed in `Python6/FinalCode/.venv`), status 529 becomes `OverloadedError`. That is an `APIStatusError` but not an `InternalServerError`, so `call_model` turns it into `LlmCallFailed`, which is not retried. A connection error that is not a timeout is also `LlmCallFailed`. The tests use it as the example of a failure that is not retried.
- **A corrupt cache halts the batch as a business-rule failure.** `load_cache` raises `RuleFailure` for bad JSON in `outputs/suggestion_cache.json`. `RuleFailure`'s docstring describes a record or batch that breaks a business rule. Because it is an `IntakeError`, the run logs `halted:` and exits with `HALTED:` and code 2.
- **The cache key does not include the note text.** The key is `note_id:model:prompt_version`, and one cache file is shared by every batch under `outputs/`. If a note's text changes but its ID does not, a new batch reuses the old reply. The evidence check then runs against the new text. The README says "A successful reply" is cached, but the code caches `OK` and `ABSTAINED` replies.
- **`MERIDIAN_DATA_DIR` is relative to the current folder.** `_path_from` uses the value as given, but every path in `settings.toml` is joined to `PROJECT_ROOT`. The demo guide says to run from the project root for this reason.
- **Some text is out of date.**
  - The `[ai] mode` comment in `settings.toml` and the README still say "one bounded model call per note". A live call can now make up to `max_attempts` calls.
  - `golden.py`'s docstring still says "The starter golden set".
  - The README project layout lists 10 of the 17 modules. `config.py`, `context.py`, `rules.py`, `results.py`, `golden.py`, `__init__.py` and `__main__.py` are not listed.
  - `python -m meridian_workbench.pipeline` now does nothing, because its `__main__` block was removed. `python -m meridian_workbench` still works.
- **Some names are not used.** `RejectCategory.RULE_FAILURE` and `RejectCategory.MISSING_SOURCE` are never used. `InventoryInfo.unit_value` is parsed and checked but not used in any result.
- **Some failure paths are not tested.** No test makes the quality gate halt, uses `reject_batch`, feeds a broken `notes.json`, quarantines a repeated shipment or inventory row, or sets `MERIDIAN_DATA_DIR`. None checks the `HALTED:` line or exit code 2 from `main()`. The lecture page's "Break it on purpose" stop says some sabotages stay green for this reason.
- **No debug leftovers.** The final `src/` and `tests/` have no `TODO`, `FIXME`, `breakpoint` or `pdb`. The new prints are `main()`'s report, `HALTED:` on stderr, and the per-retry line in `call_with_retry`. Neither tree has stray files (`.DS_Store`, `__pycache__`, `.venv`, `outputs/`, `*.tmp`, egg-info).
