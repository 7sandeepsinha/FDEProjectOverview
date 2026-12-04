# Class 3 change log — Modeling the Real World in Code

**Version:** 0.1.0 → 0.2.0
**Starter:** `Python3/Class3Init` · **Final:** `Python3/Class3final`

**Theme:** Give every kind of thing its own type. A case stops being a loose dictionary. Facts become frozen dataclasses, statuses and reasons become enums, a note becomes quoted evidence, and a model's answer becomes a separate `CaseSuggestion` that always names its case and its note. The rules return a named `AttentionDecision` instead of a tuple. Loading turns each row into a typed record and sets a bad row aside with its reason. Each case is linked to its shipment, inventory and notes. The first bounded live model call arrives behind one thin client, with a recorded fallback when the call cannot be made. `mypy` and `pytest` replace the plain `check_*.py` scripts. A golden set gets a hand-scoring sheet, and `docs/terminology.md` writes down what the words mean.

The data files (`cases.csv`, `notes.json`, `shipments.csv`), `fixtures/recorded_responses.json`, `golden/golden_set.json`, `README.md`, `__init__.py` and `__main__.py` are byte-for-byte the same in both trees.

All paths below are relative to `Class3Init/` or `Class3final/`, except the in-class demo files.

## Added

### Source modules (`src/meridian_workbench/`)

- `domain.py`: the Workbench vocabulary. Its docstring says facts, evidence and suggestions are different types.
  - Enums (`StrEnum`): `OrderStatus` (`PROCESSING`, `SHIPPED`, `DELIVERED`, `CANCELLED`), `AttentionReason` (`CLOSED`, `OVERDUE_NOT_CLOSED`, `ON_TIME`) and `IssueFamily` (`ADDRESS_CONFIRMATION`, `FAILED_DELIVERY_ATTEMPT`, `STOCK_SHORTAGE`, `CARRIER_DELAY`, `DAMAGED_IN_TRANSIT`).
  - Facts and evidence (frozen): `SupportCase` (`case_id`, `order_id`, `order_status: OrderStatus`, `promised_date: date`) and `SourceEvidence` (`note_id`, `case_id`, `text`).
  - Loading results: `RejectedRecord` (frozen: `source`, `row_number`, `raw`, `reason`) and `CaseBatch` (not frozen: `cases` and `rejected`, each with `field(default_factory=list)`).
  - Decision: `AttentionDecision` (frozen: `case_id`, `needs_attention`, `reason: AttentionReason`, `days_overdue`).
  - Linked records (frozen): `ShipmentInfo` (`carrier`, `shipment_status`, `last_scan_date`), `InventoryInfo` (`sku`, `units_on_hand`) and `CaseContext`. A context has a `case`, an optional `shipment`, an optional `inventory` and a `notes` tuple. Its docstring says it has parts and is not a kind of case.
  - Suggestions (frozen): `CallMetadata` (`mode`, `model`, `prompt_version`, `input_tokens`, `output_tokens`, `finish_reason`, `fallback_reason=None`) and `CaseSuggestion` (`case_id`, `source_note_id`, `issue_family`, `summary`, `evidence_span`, `review_required=True`, `abstained=False`, `abstain_reason`, `warnings`, `meta`). `__post_init__` raises `ValueError` if `case_id` or `source_note_id` is empty.
- `context.py`: `build_contexts(cases, notes, shipments, inventory)` returns one `CaseContext` per case. Notes are grouped by `case_id`. Shipment and inventory are looked up by `order_id`, and are `None` when there is no row.
- `llm_client.py`: a thin model client.
  - `LlmReply` (frozen): `text`, `model`, `input_tokens`, `output_tokens`, `finish_reason`.
  - Errors: `LlmError` (base), `MissingApiKeyError` and `LlmCallFailed`.
  - `call_model(prompt, settings)`: raises `MissingApiKeyError("MERIDIAN_LLM_API_KEY is not set")` when there is no key. Only then does it import `anthropic`. It makes one `messages.create` call with `timeout=settings.timeout_seconds`, `max_retries=1` and `max_tokens=settings.max_tokens`. An `anthropic.APIError` becomes `LlmCallFailed(<error type name>)`; the comment says never to put the key or the request in the message. The reply text is the joined `text` blocks, and `finish_reason` is `str(response.stop_reason)`.
- `golden.py` (`python -m meridian_workbench.golden [run|blank-sheet|score]`): the golden set.
  - `GoldenItem` (frozen): `golden_id`, `kind`, a `SupportCase`, a `SourceEvidence`, `acceptable_issue_families`, `expected_evidence_span`, `should_abstain`.
  - `load_golden(path)` builds the items from `golden_set.json`. The order ID is made up as `"O-" + case_id`.
  - `run_golden(items, settings)` runs the rule on each item. Only a flagged item goes to `get_suggestion`. Rows hold `golden_id`, `kind`, `note_text`, `rule_reason` and `suggestion`.
  - `write_blank_scoring_sheet(items, path)` writes the `SCORE_COLUMNS` header and one empty row per item.
  - `summarize_scores(path)` counts hand marks. The three `YES_NO_COLUMNS` count only `Y` and `N` and print as `"<yes> of <total>"`. `unsupported_claims` sums digits only, so blanks and `NA` are skipped. No model is involved.
  - `main()`: `run` writes `outputs/baseline_run.json` and prints one line per item (or `(rule closes this case, no model call)`). `blank-sheet` overwrites `golden/scoring_baseline.csv`. `score` prints the summary. Any other word exits with a usage message.

### Tests (`tests/`)

- `test_ai_client.py`, `test_domain.py`, `test_golden.py`, `test_loading.py` and `test_rules.py`. See [Tests](#tests).

### Docs and data

- `docs/terminology.md`: the terminology agreement. See [Docs & terminology](#docs--terminology).
- `golden/scoring_baseline.csv`: the hand-scoring sheet. Columns `golden_id`, `kind`, `issue_family_correct`, `evidence_grounded`, `unsupported_claims`, `abstention_correct`, `comment`. It has one row for each of `G-01` to `G-10`, with only `golden_id` and `kind` filled in (see Notes).
- `outputs/attention_report.json` and `outputs/baseline_run.json`: generated files on disk in the final tree. They are not tracked in git, and `.gitignore` ignores `outputs/` (see Notes).

### Config

- `config/settings.toml`:
  - `[paths] golden_dir = "golden"`.
  - `[ai]` gains `model = "claude-haiku-5-5"`, `prompt_version = "v1"`, `max_tokens = 300` and `timeout_seconds = 20`.
  - The `mode` comment changed from "Live calls arrive in Class 3" to "\"live\" makes one bounded model call per note".

## Changed

### Settings (`config.py`)

- `load_settings()` now returns a frozen `Settings` dataclass instead of a dictionary. Fields: `data_dir`, `output_dir`, `fixtures_dir`, `golden_dir`, `batch_date`, `ai_mode`, `model`, `prompt_version`, `max_tokens`, `timeout_seconds` and `api_key`.
- `api_key` is `field(default=None, repr=False)`. The comment says this keeps the key out of `print(settings)` and error messages. It is read from `MERIDIAN_LLM_API_KEY`; an empty value becomes `None`.
- `model` is read from `MERIDIAN_LLM_MODEL`, then `[ai] model`. `prompt_version`, `max_tokens` and `timeout_seconds` come only from the file (`int` and `float`).
- New `AI_MODES = ("recorded", "live")`. A mode outside it now raises `ValueError("MERIDIAN_AI_MODE must be one of ...")`. The starter accepted any text.

### Loading (`loaders.py`)

- `load_cases(path)` returns a `CaseBatch` instead of a list of dictionaries. Each row becomes a `SupportCase` with `OrderStatus(...)` and `date.fromisoformat(...)`. A row that raises `ValueError` becomes a `RejectedRecord(path.name, row_number, str(dict(row)), str(error))`. Row numbers start at 2 (the header is row 1).
- `load_notes(path)` returns a list of `SourceEvidence` instead of raw dictionaries.
- New `load_shipments(path)` returns `{order_id: ShipmentInfo}`, and new `load_inventory(path)` returns `{order_id: InventoryInfo}`. The starter never read these two files.
- All functions now have type hints.

### Rules (`rules.py`)

- `CLOSED_STATUSES` is now a `frozenset` of `OrderStatus` members instead of a set of strings.
- `days_overdue(promised_date: date, as_of)` takes a real date. The starter took text and parsed it inside.
- `needs_attention(case: SupportCase, as_of)` returns an `AttentionDecision(case_id, needs_attention, reason, days_overdue)` instead of a `(flag, reason)` tuple. `days_overdue` is 0 for closed and on-time cases. It reads `case.order_status` with a dot, not `case["order_status"]`.
- It imports only `datetime` and `domain`.

### Results (`results.py`)

- `build_result(case: SupportCase, note: SourceEvidence | None, as_of)` uses the `AttentionDecision`. It no longer calls `days_overdue` itself.
- Enum and date values are turned into text for the report: `order_status`, `reason` and `promised_date` (ISO).
- Every row now has a `"suggestion": None` key. The docstring says facts and suggestions stay in separate keys.
- New `suggestion_to_dict(suggestion)`: `asdict` of the suggestion, with `issue_family` as text (or `None`) and `warnings` as a list.

### AI step (`ai_client.py`)

- The starter `get_suggestion(note_id, settings)` returned the raw fixture dictionary and raised `NotImplementedError` for any mode but `recorded`.
- New `get_suggestion(case_id, note, settings, caller=call_model) -> CaseSuggestion`.
  - Recorded mode reads the fixture.
  - Live mode calls `caller(build_prompt(note), settings)`. Any `LlmError` falls back to the fixture with mode `recorded_fallback` and the error text as `fallback_reason`.
  - A live reply keeps `model`, `prompt_version`, token counts and `finish_reason` in `CallMetadata`.
- New `Caller = Callable[[str, Settings], LlmReply]`, so tests can pass a fake.
- New `build_prompt(note)`: asks for ONE JSON object with `issue_family` (one of the `IssueFamily` values, or null), `summary`, `evidence_span` (an exact quote) and `review_required`. It tells the model to set the fields to null and ask for review if the note does not say what the problem is: "Do not guess."
- New `suggestion_from_data(data, case_id, note, meta)` checks every answer:
  - An unknown `issue_family` adds a warning and leaves the family `None`.
  - An `evidence_span` that is not in the note text adds `"evidence_span does not appear in the note"`.
  - No family means `abstained`, with `abstain_reason` `"no issue family"` if none was given.
  - `review_required` is forced to `True` when the answer abstained or has warnings. It defaults to `True` when missing.
  - `case_id` and `source_note_id` come from the caller and the note, not from the answer.
- New `parse_reply(text, ...)`: takes the text from the first `{` to the last `}`. Text that is not a JSON object becomes an abstention with `"the reply was not valid JSON"`.
- New `read_recorded(case_id, note, settings, mode, fallback_reason)`: meta model and finish reason are `"recorded"`, tokens are 0. A note with no recorded response becomes an abstention with `"no recorded response for this note"`.

### Pipeline (`pipeline.py`)

- New `run(settings) -> list[dict]`. It loads cases, notes, shipments and inventory, and builds contexts with `build_contexts`.
- It prints `REJECTED row <n> of <file>: <reason>` for each rejected case row.
- For each context the latest note is used (`context.notes[-1]`, with the comment "the latest note wins"). The starter also kept the last note per case, through a dictionary.
- A result that `needs_interpretation` (flagged and has a note) gets `get_suggestion(...)`, stored with `suggestion_to_dict`.
- The two asserts stay: one result per case, and no repeated `case_id`.
- `main()` calls `run`, writes `outputs/attention_report.json`, and prints each flagged case. A flagged case with a suggestion gets a second line: `suggestion (<mode>): <family or ABSTAINED>, review_required=<bool>`.
- The starter pipeline never imported `ai_client`.

### Project files

- `pyproject.toml`: `version` 0.1.0 → 0.2.0. `dependencies` gains `anthropic==1.15.0`. `dev` gains `mypy==1.11.2` and `pytest==8.3.3`. New `[tool.mypy]` (`python_version = "3.11"`, `files = ["src", "tests"]`, `disallow_untyped_defs = true`, `warn_unused_ignores = true`). New `[tool.pytest.ini_options] testpaths = ["tests"]`.
- `requirements.txt`: adds `anthropic==1.15.0`, `mypy==1.11.2` and `pytest==8.3.3`.
- `.gitignore`: adds `.mypy_cache/` and `.pytest_cache/`.
- `.env.example`: the `# MERIDIAN_LLM_MODEL=claude-haiku-5-5` line was removed. The key comment changed from "Needed only when MERIDIAN_AI_MODE=live..." to "Placeholder for Class 3. Not used yet." (see Notes).
- `data/inventory.csv` and `fixtures/cases_bad_rows.csv`: only the final newline was removed. The values are the same.

## Removed

- `tests/check_rules.py`: plain assertion checks on `needs_attention` with dictionaries and on `days_overdue("2025-03-07", ...)`. Replaced by `tests/test_rules.py`.
- `tests/check_ai_boundary.py`: checked recorded suggestions for `N-01` and `N-02`, and that `rules.py` does not mention `ai_client`. Replaced by `tests/test_ai_client.py`.
- The lecture removes both files with `rm tests/check_rules.py tests/check_ai_boundary.py`.
- Code that was dropped:
  - The dictionary form of settings, cases, notes and rule results.
  - The `NotImplementedError` for live mode in `ai_client.get_suggestion`, and `_read_recorded`.
  - The text-to-date parsing inside `rules.days_overdue`.

## Behaviour changes / outputs

- **Console output.** `python -m meridian_workbench` now prints a suggestion line under each flagged case that has a note. With the shipped data, the expected output in `README.md` is: `C-1002` `ADDRESS_CONFIRMATION, review_required=False`, `C-1004` with no suggestion (no note), `C-1005` `ABSTAINED, review_required=True`, `C-1006` `FAILED_DELIVERY_ATTEMPT, review_required=True`, then `4 of 7 cases need attention`. The flagged cases and day counts are the same as in the starter.
- **Report shape.** `outputs/attention_report.json` keeps the same keys and text values, and adds a `suggestion` key to every row. It is `null` unless the case was flagged and has a note. A suggestion holds `case_id`, `source_note_id`, `issue_family`, `summary`, `evidence_span`, `review_required`, `abstained`, `abstain_reason`, `warnings` and `meta`.
- **Bad case rows are caught at load.** In the starter a row stayed text: an unknown status such as `RETURNED` passed as an open case, and a non-ISO date raised `ValueError` later, in `rules.days_overdue`. Now such a row becomes a `RejectedRecord` and is printed. `fixtures/cases_bad_rows.csv` loads 2 cases (`C-2001`, `C-2004`) and rejects rows 3 (`RETURNED`) and 4 (`07/03/2025`).
- **Live mode exists.** `MERIDIAN_AI_MODE=live` makes one call for each flagged case that has a note. With no key, or when the call fails with an `anthropic.APIError`, the suggestion falls back to the recorded answer with `meta.mode = "recorded_fallback"` and a `fallback_reason`.
- **Bad mode stops start-up.** Any `MERIDIAN_AI_MODE` other than `recorded` or `live` raises `ValueError` in `load_settings()`.
- **Answers are checked.** An unknown family or a quote that is not in the note forces `review_required=True` and adds a warning. Unreadable text becomes an abstention that keeps its IDs.
- **New output file.** `python -m meridian_workbench.golden run` writes `outputs/baseline_run.json`.

## Tests

README before → after: unchanged. Both READMEs already say `26 passed`, `Success: no issues found` and `All checks passed!`.

The starter had no pytest tests, and its `pyproject.toml` and `requirements.txt` had no `pytest` or `mypy`. It had two plain scripts, run by hand. The final tree has 26 test functions in 5 files (counted from the code). The lecture's stop 9 also gives `Success: no issues found in 17 source files`; the final tree has 12 `.py` files in `src/` and 5 in `tests/` (counted).

- `tests/test_ai_client.py` (10 tests).
  - Recorded mode needs no key and gives `ADDRESS_CONFIRMATION` with mode `recorded`.
  - A live call keeps `("live", "test-model", "v1")`, tokens `(120, 40)` and `end_turn`.
  - A missing key and a failed call both fall back to `recorded_fallback`. The missing-key case keeps `fallback_reason == "MERIDIAN_LLM_API_KEY is not set"`.
  - An ungrounded quote forces review and adds the warning.
  - A reply that is not JSON becomes an abstention that keeps `C-1002` and `N-01`.
  - Every recorded suggestion keeps the given `case_id` and `source_note_id`.
  - The prompt lists `STOCK_SHORTAGE` and says `Do not guess`.
  - `repr(settings)` does not show the key.
  - `rules.py` does not contain the text `ai_client`, `llm_client`, `anthropic`, `config` or `loaders`.
- `tests/test_domain.py` (5 tests).
  - `SupportCase` is frozen (`FrozenInstanceError`).
  - `OrderStatus("RETURNED")` raises `ValueError`.
  - Two `CaseBatch` objects do not share their lists.
  - `CaseSuggestion` refuses an empty `case_id` or `source_note_id`.
  - `SupportCase` has no `issue_family` field, and `CaseSuggestion` is not a subclass of `SupportCase`.
- `tests/test_golden.py` (4 tests).
  - The golden set has 8 to 10 items, every kind (`CLEAR`, `RULE_ONLY`, `AMBIGUOUS`, `INSUFFICIENT`, `ABSTAIN`) and unique IDs.
  - Every expected evidence span is quoted from its note.
  - Items that should abstain expect no family.
  - `summarize_scores` on a small sheet gives `2 of 3`, `2 of 3`, `0 of 1` and `1` unsupported claim.
- `tests/test_loading.py` (4 tests), on the real data files.
  - `cases.csv` gives 7 unique cases and no rejected rows.
  - Every note points at a real case.
  - Contexts link `C-1002` to `N-01` and a `HELD_AT_DEPOT` shipment. `C-1004` has no shipment and 0 units on hand. `C-1001` has no notes.
  - `cases_bad_rows.csv` gives `C-2001` and `C-2004`, and rejects rows 3 and 4 with `RETURNED` and `07/03/2025` in the reasons.
- `tests/test_rules.py` (3 tests).
  - A delivered case is never flagged (`CLOSED`).
  - An overdue shipped case is flagged with 3 days.
  - A case promised today is `ON_TIME`.

## Docs & terminology

- `docs/terminology.md` (new): an agreement between the Workbench engineer and the Meridian ops lead. It says that if the code or a report does not match the page, "the page wins and the code gets fixed".
  - Six terms, each with where it lives: Case (`SupportCase`), Evidence (`SourceEvidence`), Source-of-truth fact (`SupportCase`, `ShipmentInfo`, `InventoryInfo`), Decision (`AttentionDecision`), Suggestion (`CaseSuggestion`) and Rejected record (`RejectedRecord`).
  - Four rules: only a source file can change a fact; a quoted span must be exact; abstain and ask for review when a note does not say what the problem is; "needs attention" is decided by the rules, never the model.
- `README.md` is unchanged. It already described the final tree in the starter (see Notes).

## In-class demo files

All in `Python3/`, outside the two trees.

- `Demo.py`: a plain `Case` class with a hand-written `__repr__` (`==` is `False` for equal values) next to a `@dataclass` `CaseRecord` (`==` compares fields), then how a loose dictionary accepts a wrong status spelling.
- `Demo2.py`: a `StrEnum` `OrderStatus`. It lists the members, shows `OrderStatus.SHIPPED == "SHIPPED"` is `True`, and has the `OrderStatus("RETURNED")` `ValueError` line commented out.
- `DomainModel/domain.py`: a working copy of the final `domain.py`. The only content differences are an extra `# ---- Loading results ----` heading and an unfinished comment on `SupportCase`.
- `DomainModel/context_demo.py`: builds `CaseContext` by hand for `C-1002`, `C-1004` and `C-1007`, and prints shipment, stock and note count, checking for `None` first. It imports `from domain import ...`, so it runs from `DomainModel/`.
- `rules_broken.py`: the starter rules with a typed `SupportCase` (date field) inlined. It has two mismatches for `mypy` to find: `case["order_status"]` on a dataclass, and a `date` passed to a `str` parameter.
- `rules_fixed.py`: both fixes (dot access, and `days_overdue` takes a `date`). Its `__main__` prints the `(flag, reason)` tuple for `C-1001` to `C-1003`. It still returns a tuple and uses `str` for the status, unlike the final `rules.py`.

## Notes

- **The README is the same in both trees.** The starter README already describes Class 3: `pytest` and `mypy`, `26 passed`, the golden commands, live mode, `golden/scoring_baseline.csv` and `docs/terminology.md`. None of these exist in the starter, and `pytest`/`mypy` are not in its requirements. The starter pipeline prints no suggestion lines, so the README's expected output does not match the starter.
- **`.env.example` looks reversed.** The starter's file lists `MERIDIAN_LLM_MODEL` and says the key is needed for live mode. The final file drops the model line and says the key is a "Placeholder for Class 3. Not used yet." But the final `config.py` reads both `MERIDIAN_LLM_MODEL` and `MERIDIAN_LLM_API_KEY`, and the README says to put the key in `.env` for live mode.
- **The scoring baseline is blank.** The lecture gives the baseline as "6 of 6 families, 6 of 7 grounded, 1 of 3 abstentions, 2 unsupported claims" and warns not to forget to commit `golden/scoring_baseline.csv`. The final sheet has no marks. From `summarize_scores`, `golden score` on it would print `0 of 0` for each Y/N column and `0` unsupported claims.
- **`outputs/` is present but ignored.** `.gitignore` ignores it, the README says "not committed", and git does not track it. `outputs/attention_report.json` came from a live run with no key: all three suggestions have `mode: "recorded_fallback"` and `fallback_reason: "MERIDIAN_LLM_API_KEY is not set"`. A default run writes `"recorded"`. `outputs/baseline_run.json` is in recorded mode.
- **A lecture slip no longer applies.** Stop 7 says "A typo like recroded also goes live." The final `load_settings()` raises `ValueError` for any mode outside `AI_MODES`. `get_suggestion` itself still treats every mode other than `recorded` as live, but a typo can no longer reach it through `load_settings()`.
- **A lecture command names a missing file.** The command list includes `mypy src/meridian_workbench/demo_optional.py`. No `demo_optional.py` exists in either tree or in `Python3/`. The scratch files the lecture runs (`scratch_dict.py`, `scratch_case.py`, `scratch_dataclass.py`) are also not present; the lecture deletes them in stop 6.
- **Shipment and inventory are linked but not used.** `pipeline.run` loads both and builds contexts, but reads only `context.case` and `context.notes`. Neither appears in the report or the rules.
- **Only case rows are rejected.** `load_shipments` and `load_inventory` do not catch errors. A bad date or number in those files raises `ValueError` and stops the run.
- **The golden set makes up order IDs.** `load_golden` uses `"O-" + case_id` (for example `O-C-1002`), while the real order for `C-1002` is `O-5002`. The rules do not read `order_id`, so the output is not affected.
- **Only `anthropic.APIError` is translated.** Any other exception in `call_model` is not an `LlmError`, so it skips the recorded fallback and reaches the caller.
- **README layout is short of two modules.** The `src/` line lists "domain types, loaders, rules, results, ai_client, llm_client". `context.py` and `golden.py` are not named.
- **The recorded answers include planted faults, unchanged from the starter.** `GN-07`'s summary adds "because of bad weather", which the note does not say. `GN-09` quotes "parcel delayed", which is not in the note, so the code adds a warning and forces review. `GN-08` picks one family with `review_required: false` on the `AMBIGUOUS` item. The lecture uses these for hand scoring. The fixtures' own `source_note_id` key is not read by the code.
- **Demo file comments do not match their code.**
  - `Demo.py`: the comment on `case.get("order_status")` says it gives `None` because of a typo, but the key is spelled correctly. The comment on `case["order_status"]` says `KeyError on purpose`, but the key exists, so it prints `Delivered`. The lecture's version uses the typo `order_staus`. `main()` also prints `Hello, world!`, and there is a comment about a custom `__eq__` with no code.
  - `Demo2.py`: the docstring says `python enum_demo.py`.
  - `DomainModel/domain.py`: the comment `# if frozen true, means all objects of this class` is unfinished.
  - `rules_broken.py`: the lecture's mypy step names lines 10, 18 and 20. In this file the same lines are 17, 25 and 27, because it inlines `SupportCase`.
- **Tracked build files at the class level.** `Python3/DomainModel/__pycache__/domain.cpython-314.pyc` and `Python3/.DS_Store` are tracked in git.
- **Whitespace.** In both trees, blank lines in the `.py` files hold a single space. The selected ruff rules (`E`, `F`, `I`) do not check this. The first line of `config/settings.toml` gained an extra space after `#`.
- **No debug leftovers.** The new and changed source has no `breakpoint`, `pdb`, `TODO` or `FIXME`. The `print` calls in `pipeline.py` and `golden.py` are console output.
