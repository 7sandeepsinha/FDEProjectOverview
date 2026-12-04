# Class 10 change log — Code That Survives the Next Engineer

**Version:** 0.8.0 → 0.9.0
**Starter:** `Python10-Code-That-Survives-the-Next-Engineer/StarterCode/meridian_workbench` · **Final:** `Python10-Code-That-Survives-the-Next-Engineer/FinalCode/meridian_workbench`

**Theme:** Make the Workbench safe for the next engineer to change. The core now depends on small promises it owns (ports), not on files, folders or a vendor SDK. Files and vendors live in adapters. A provider is picked by one setting. The prompt becomes a versioned contract with a pinned fingerprint. A provider comparison reads golden-set results against requirements that were written down first. A test fails if the core imports an adapter. The class also adds decision records (ADR), a branching and review guide, and a review exercise. Recorded runs give the same answers: the README's expected run output, including `batch B-1bf9b12a0999`, is the same in both READMEs.

The starter already had `src/meridian_workbench/vendor_sim.py` (the SIMULATED "Northwind" vendor), `config/providers.toml` and the Northwind prices in `config/prices.toml`. In the starter nothing imported them. They are unchanged. Class 10 adds the code that uses them.

All paths below are relative to `meridian_workbench/`, except the teaching scripts.

## Added

### Source modules (`src/meridian_workbench/`)

- `ports.py`: the boundaries of the core. The module docstring says the core imports this file and never imports an adapter.
  - `RecordSource` (Protocol): `name`, `exists()`, `records()` gives `(position, raw record)` pairs, and `identity()` gives bytes that change when the content changes. Judging a record is not the source's job.
  - `SourceSet` (frozen dataclass): the four sources of a run (`cases`, `notes`, `shipments`, `inventory`) plus `where`, a short phrase that says where they live. `all()` returns the four in order.
  - `LlmRequest` (frozen dataclass): `prompt`, `model`, `max_tokens`, `timeout_seconds`. No `Settings` and no key.
  - `LlmReply` and the errors `LlmError`, `MissingApiKeyError`, `LlmTimeout`, `LlmRateLimited`, `LlmServerError` and `LlmCallFailed`. These moved here from `llm_client.py`.
  - `LlmClient` (`runtime_checkable` Protocol): `name` and `complete(request) -> LlmReply`. A client must raise only our `Llm` errors, and must not put the key or the prompt in an error message.
  - Output ports: `ReportSink` (`write_quarantine`, `write_results`, `write_document`), `RunJournal` (`read_document`, `log_attempt`, `open_logger`), and `BatchStore`, which is both in one object.
- `judge.py`: the business logic of loading, moved out of `loaders.py`. It accepts or quarantines each raw record from a `RecordSource` and never opens a file. It has `flat`, `iter_cases`, `load_cases`, `load_notes`, `load_shipments` and `load_inventory`. They take a source, not a path. The function bodies are the same as the starter's `loaders.py`.
- `file_adapters.py`: the only place that opens a source file or writes a batch folder. Its docstring says the bytes written are the same as before Class 10.
  - `CsvFileSource`: the position is the line number, starting at 2. `identity()` is the file bytes.
  - `JsonListFileSource`: the position is the place in the list, starting at 1. It raises `UnreadableSource` for bad JSON or a non-list. This check moved here from `loaders.load_notes`.
  - `folder_sources(data_dir)` builds a `SourceSet` from the four files.
  - `FolderStore(root)`: one batch folder. It writes `quarantine.csv`, `attention_report.json` (through `write_json_array`) and JSON documents (through `write_json_atomic`). It reads documents back, appends to `attempts.log` and opens a `RunLogger` on `run.log.jsonl`.
- `memory_adapters.py`: the same ports in memory, for tests, dry runs and demos. No file is touched.
  - `MemoryRecordSource(name, items, first_position=1, identity=None)`. If no identity is given, it is built from the records as sorted JSON.
  - `MissingMemorySource`: `exists()` is `False`, and reading raises `MissingSource`.
  - `copy_to_memory` and `memory_sources(sources)` copy any `SourceSet` into memory, with the same records and the same identity bytes.
  - `MemoryStore`: keeps `quarantine`, `results`, `documents`, `attempts` and `events` as plain attributes. `write_results` collects everything first, so a failure keeps nothing. `open_logger` sends log events to `events` through the new `RunLogger(emit=...)`.
- `providers.py`: the only code that knows a vendor's SDK, wire format or error types.
  - `ProviderAdapter` (ABC), a template method. `complete()` checks the key, then calls `_send`. It lets our own `LlmError` through and turns any other exception into one of ours with `_translate`. Then it converts the reply with `_to_reply`. The key is kept in `_api_key`. The docstring explains the choice: an ABC here (we own the family and want shared code), a Protocol for `LlmClient`.
  - `AnthropicAdapter(api_key, sdk_factory=_anthropic_sdk)`: the Anthropic SDK code that used to be in `llm_client.call_model`, still with `max_retries=0`. The SDK factory can be swapped, so tests use a fake SDK.
  - `NorthwindAdapter(api_key, transport)`: speaks the Northwind wire format from `vendor_sim.py` (`max_output`, `deadline_s`, `input`, `output` blocks, `prompt_tokens`/`completion_tokens`). `NORTHWIND_STOP` maps `stop`/`length`/`filtered` to `end_turn`/`max_tokens`/`refusal`. Status 429 becomes `LlmRateLimited`, 5xx becomes `LlmServerError`, and anything else becomes `LlmCallFailed`.
  - `build_client(settings)`: picks the adapter from `settings.provider` (`"anthropic"` or `"northwind"`). Any other value raises `UnknownProvider` (a `ValueError`).
- `prompt_contract.py`: the prompt as a versioned contract.
  - `V2_TEMPLATE`: the same words `ai_client.build_prompt` used to build inline.
  - `PromptContract(version, template)`: `render(note)`, `reply_keys` (read from `SuggestionContract.model_fields`), and `fingerprint` (12 hex characters of a SHA-256 over the template, the allowed `IssueFamily` values and the reply keys).
  - `PROMPTS = {"v2": ...}` and `CURRENT = "v2"`.
  - `get_prompt(version)` and `check_prompt_version(version)`. Both raise `UnknownPromptVersion` (a `ValueError`) for an unregistered version. `check_prompt_version` also raises for a registered version that is not `CURRENT`.
- `provider_compare.py` (`python -m meridian_workbench.provider_compare`): compares candidate providers on the same golden cases with the same prompt contract. It keeps three kinds of fact apart: measured, simulated and asserted.
  - `MeteredClient`: a decorator around any `LlmClient` that counts calls and tokens.
  - `Candidate(key, model, client)` and `default_candidates`: three SIMULATED candidates. `incumbent` is `demo_model` wrapped in `CallerClient`. `northwind-lite` and `northwind-pro` are `NorthwindAdapter` with `NorthwindSimulator`.
  - `measure()` runs `evaluation.evaluate` in live mode, in a temporary output folder, with the call cap, the short-note skip and concurrency switched off. It returns `measured` (scores, invalid reasons, usable suggestions, tokens, assumed cost), `simulated` (seconds from `simulated_seconds_per_call`) and `asserted` (region, retention, training, requests per minute from `config/providers.toml`).
  - `check_requirements(row, requirements)` returns one plain sentence for each requirement a candidate fails. `compare()` adds `failed_requirements` and `verdict` (`PASS`/`FAIL`) to each row. The report has no clock in it.
  - `render(report)` prints three tables: MEASURED, SIMULATED and ASSERTED, and REQUIREMENTS. `main()` writes `outputs/provider_comparison.json` and prints the tables.

### Tests (`tests/`)

- `test_architecture.py`, `test_client_contract.py`, `test_ports.py`, `test_prompt_contract.py` and `test_provider_compare.py`. See [Tests](#tests).

### Docs (`docs/`)

- `adr/0001-llm-client-port.md`: "Put every model call behind one narrow client port". Status accepted, dated 2026-11-13. It records the context (one vendor, `call_model` as a default argument in three places), the decision, three rejected alternatives, trade-offs (one more layer, two seams for a while, a simulated vendor proves only the shape of a swap) and consequences. Next steps, in order: the price table, the suggestion cache, `MERIDIAN_OUTPUT_DIR`, then the `Caller` seam.
- `ports_and_adapters.md`: a table of the four ports with their adapters and fakes. It states the rule (the core never imports an adapter) and where the choices are made (`run_batch`, `main`, `run_batch_with`). It gives steps to add a data source and to add a model provider, and lists what is still not behind a port.
- `decision_documents.md`: when to write an ADR, an RFC or a design document. It compares their question, timing, audience, length and ending.
- `branching_and_review.md`: trunk-based development as the project uses it, GitFlow for comparison, merge conflicts as questions, and review with evidence (file and line, command, printed line, ask). It also gives an order of checks for a review.

### Config

- `config/settings.toml`: new `[ai] provider = "anthropic"`, with a comment naming `"anthropic"` and `"northwind"` (simulated). A new comment on `prompt_version` says it must name a prompt registered in `prompt_contract.py`.

## Changed

### Model boundary

- `llm_client.py`: rewritten as a bridge between the older `Caller` seam and the new `LlmClient` port.
  - `request_from(prompt, settings)` builds an `LlmRequest` from `Settings`. The key stays with the adapter.
  - `as_caller(client)` turns an `LlmClient` into a `Caller`, so the pipeline can run on any provider.
  - `CallerClient(name, caller, settings)` turns an older `Caller` into an `LlmClient`. It copies `model`, `max_tokens` and `timeout_seconds` from the request into `Settings`.
  - `call_model` is now a thin wrapper around `AnthropicAdapter`, imported inside the function. The SDK is no longer imported here.
  - `LlmReply` and the `Llm` errors are re-exported from `ports.py` (listed in `__all__`), so older imports still work.
- `gateway.py`: `ModelGateway(settings, caller, ...)` now needs a `caller`. The `call_model` default is gone. `LlmReply` is imported from `ports`, and `llm_client` is no longer imported.
- `ai_client.py`:
  - `build_prompt(note)` now returns `get_prompt(CURRENT).render(note)`. The inline text moved to `prompt_contract.V2_TEMPLATE`, and the `IssueFamily` import was removed.
  - `get_suggestion(..., caller=None)`: the default was `call_model`. A live call that reaches the model with no caller now raises the new `MissingCaller` (a `RuntimeError`). Recorded mode, skipped notes, cache hits and the call cap all return before this check.
  - The `Llm` names are imported from `ports` instead of `llm_client`.
- `async_ai.py` and `retry.py`: `LlmError`, `LlmRateLimited`, `LlmReply`, `LlmTimeout` and `LlmServerError` are now imported from `ports`. No logic changed.
- `evaluation.py`: `evaluate(items, settings, eval_version, caller=None)` takes an optional caller and passes it to `get_suggestion`. `provider_compare` uses this. `main()` passes no caller.

### Loading, sources and batch identity

- `loaders.py`: now a thin layer kept for the names older code and tests use. Each function takes a path, builds `CsvFileSource` or `JsonListFileSource`, and calls `judge`. `iter_csv_rows` returns `CsvFileSource(path).records()`. `flat` is re-exported from `judge`, and the module has an `__all__`. The judging code and the `UnreadableSource` checks moved out.
- `sources.py`: new `pull_sources(sources: SourceSet, *, workers, timeout, delays, logger)` pulls notes, shipments and inventory from any sources, using `judge.load_*`. `pull_lookups(data_dir, ...)` is kept for older callers and wraps `pull_sources(folder_sources(data_dir), ...)`.
- `reconcile.py`: new `require_source_set(sources)` names every missing source in one error, worded `required source(s) missing from <where>: ...`. `require_sources(data_dir)` stays.
- `batch.py`: new `batch_id_from_parts(parts, batch_date, rules_text)` hashes `(name, identity bytes)` pairs. The hash steps are the same as before (date, rules, then each name and content sorted by name, with `\0` separators). `batch_id_for(files, ...)` now reads the files and calls it, so it gives the same ID as before.
- `logs.py`: `RunLogger(path, batch_id, attempt_id, *, emit=None)`. By default an event is still appended to the file (now in `_append_to_file`). With `emit`, the event goes to that callback instead. `MemoryStore` uses this.

### Pipeline (`pipeline.py`)

- `Intake.cases_path: Path` became `Intake.cases: RecordSource`. `Intake.iter_cases()` re-reads cases from the source.
- `run_intake(sources: SourceSet, settings, store: BatchStore, ...)` replaces `run_intake(data_dir, settings, out_dir, ...)`. It calls `require_source_set` and `pull_sources`, names the cases ledger after `sources.cases.name`, and writes the quarantine with `store.write_quarantine`.
- New `run_batch_with(sources, store_for, settings, caller, acaller=None, pull_delays=None)`. Its docstring calls it "the core of the application". It knows no folder, file name or vendor.
  - The batch ID comes from `batch_id_from_parts` over each source's `identity()`.
  - `store_for(batch_id)` opens the store. The rerun check is `store.read_document("summary.json")`.
  - Results go through `store.write_results`. `run_report.json`, `cost_report.json` and `summary.json` go through `store.write_document`. Attempts go through `store.log_attempt`, and the logger comes from `store.open_logger`.
  - In live mode, `provider` is added to the rules that make the batch ID.
- `run_batch(data_dir, settings, caller=call_model, ...)` keeps its old signature. Its docstring calls it the composition root: it builds `folder_sources(data_dir)` and a `FolderStore` under `outputs/batches/<batch id>/`, then calls `run_batch_with`.
- `main()`: in live mode the caller is `as_caller(build_client(settings))`. In recorded mode it is `call_model`, which recorded mode never calls.
- Imports: `pipeline.py` now imports `file_adapters`, `providers` and `llm_client.as_caller`. It no longer imports `write_json_array`, `write_quarantine`, `log_attempt`, `write_json_atomic`, `REQUIRED_SOURCES` or `require_sources`.

### Settings (`config.py`)

- `Settings.provider: str = "anthropic"`. It is read from `MERIDIAN_LLM_PROVIDER`, then `[ai] provider`, then `"anthropic"`. The value is not checked here; `build_client` checks it.
- `load_settings()` calls `check_prompt_version(raw["ai"]["prompt_version"])`. A prompt label that names no registered prompt, or a registered one that is not `CURRENT`, stops start-up with `UnknownPromptVersion`.

### Project files

- `pyproject.toml`: `version` 0.8.0 → 0.9.0. `[tool.mypy] python_version` 3.11 → 3.12 (see Notes).
- `README.md`: a new section "Ports, adapters and providers (Class 10)". New project-layout lines for the Class 10 modules. `config/` now lists `providers.toml`, and `docs/` lists the new documents and `adr/`. The check line now says `311 passed, 1 xfailed` and `82 source files`.

## Removed

- No file was removed.
- Code that moved or was dropped:
  - The SDK code and the reply/error class definitions in `llm_client.py` moved to `providers.AnthropicAdapter` and `ports.py`.
  - The judging code in `loaders.py` moved to `judge.py`.
  - The prompt text in `ai_client.build_prompt` moved to `prompt_contract.V2_TEMPLATE`.
  - `call_model` is no longer the default for `get_suggestion` or `ModelGateway`.
  - `Intake.cases_path` was replaced by `Intake.cases`.
- `call_model` no longer raises `MissingApiKeyError` itself or catches `anthropic.*` errors. `ProviderAdapter.complete` and `AnthropicAdapter._translate` now do this.

## Behaviour changes / outputs

- **Recorded runs: same outputs.** The expected run output in the README is the same in both versions, including `batch B-1bf9b12a0999`. `sample_output/`, `fixtures/`, `golden/` and `data/` are unchanged. `file_adapters.py` says the bytes written are the same as before Class 10. `tests/test_prompt_contract.py` pins that the prompt bytes match what Class 9 sent, for `NOTE` and for all twelve golden notes. `tests/test_ports.py` checks that a run on files and a run on memory give the same batch ID, results and documents.
- **Batch IDs in live mode change.** `provider` is now part of the live-mode rules, so a live batch gets a different ID from Class 9 for the same inputs. A finished Class 9 live batch is not reused. Recorded batch IDs do not change, because the field is added only in live mode.
- **Provider choice.** `python -m meridian_workbench` in live mode uses the adapter named by `MERIDIAN_LLM_PROVIDER` or `[ai] provider`. The README example runs the simulated Northwind vendor with no key and no network: `MERIDIAN_LLM_PROVIDER=northwind MERIDIAN_LLM_MODEL=northwind-pro MERIDIAN_LLM_API_KEY=demo`.
- **Prompt version is checked at start-up.** `load_settings()` now fails if `[ai] prompt_version` is not `"v2"`. In the starter, any label was accepted (the `s7_label_bug.py` script shows this on both trees).
- **No silent default provider.** A live `get_suggestion` call that reaches the model without a caller raises `MissingCaller`. Two entry points pass no caller: `golden.run_golden` (`python -m meridian_workbench.golden run`) and `evaluation.main` (`python -m meridian_workbench.evaluation`). Both are fine in recorded mode, which is the default. With `MERIDIAN_AI_MODE=live` they now stop with `MissingCaller`, where the starter called Anthropic through `call_model`.
- **Wider error translation.** The starter's `call_model` caught only `anthropic.APIError` subclasses. `ProviderAdapter.complete` turns any non-`LlmError` exception raised in `_send` into `_translate(...)`, which for unknown errors is `LlmCallFailed(<type name>)`. Such a failure now ends as an `UNAVAILABLE` suggestion instead of an uncaught exception.
- **New output file.** `python -m meridian_workbench.provider_compare` writes `outputs/provider_comparison.json`. Its tests expect only `incumbent` to pass. `northwind-pro` fails on data region (`us`) and retention (30 days), even with 10 of 10 abstentions correct. `northwind-lite` has 3 replies rejected with `quote_not_in_note`.

## Tests

README before → after: `220 passed, 1 xfailed` and `Success: no issues found in 69 source files` → `311 passed, 1 xfailed` and `Success: no issues found in 82 source files`.

No existing test file changed. `tests/conftest.py` and `tests/fakes.py` are unchanged. The five new files below hold 91 tests, counted from the code with parametrized cases included. That matches 311 − 220.

- `tests/test_architecture.py` (`unit`, 27 tests). It reads each module with `ast`, including imports inside functions.
  - None of the 22 `CORE` modules may import an adapter (`file_adapters`, `memory_adapters`, `providers`, `vendor_sim`, `llm_client`) or `anthropic`.
  - `anthropic` is imported only in `providers.py`.
  - Only `config.py` and `operator_view.py` read the environment. The comment calls `operator_view.py` a finding left for later.
  - No core function has `call_model` as a default.
  - `rules.py` imports only `datetime` and `domain`.
  - `ports.py` imports only `domain` and `logs` from the package.
- `tests/test_client_contract.py` (`contract`, 35 tests). The same checks run on `AnthropicAdapter` (with a fake SDK) and `NorthwindAdapter` (with `NorthwindSimulator`).
  - A good call returns an `LlmReply` with whole-number token counts.
  - A timeout, 429, 503 and 400 become exactly `LlmTimeout`, `LlmRateLimited`, `LlmServerError` and `LlmCallFailed`.
  - No error and no `repr` shows the key or the prompt.
  - A missing or empty key raises `MissingApiKeyError` with the message `MERIDIAN_LLM_API_KEY is not set`.
  - A cut reply reports `max_tokens`, and a filtered reply reports `refusal`.
  - `ProviderAdapter` cannot be made on its own, and a subclass missing `_translate` fails when it is made.
  - A plain class with the right shape is an `LlmClient`. `isinstance` on a Protocol checks names, not signatures.
  - The `as_caller` and `CallerClient` bridges work, and a request holds no key.
  - `build_client` follows `provider` and rejects an unknown name.
  - The simulator is deterministic, and `expand` writes out abbreviations.
- `tests/test_ports.py` (`unit`, 10 tests).
  - A memory copy gives the same names, records and identity as the files.
  - Identity changes when the content changes, and literal records get an identity from their content.
  - Bad JSON and a non-list raise the same `UnreadableSource` messages as before.
  - All missing sources are named at once.
  - A batch on files and a batch on memory give the same batch ID, summary, results, documents and empty quarantine.
  - A run on literal records opens only `prices.toml` and `suggestion_cache.json.tmp`, the two boundaries left.
  - A rerun on a `MemoryStore` reuses the finished batch with no new calls.
  - A halted run logs `halted:`, writes no `summary.json`, and still writes the quarantine.
  - `FolderStore.write_results` never leaves a half-written report.
- `tests/test_prompt_contract.py` (`contract`, 8 tests).
  - Every registered version is pinned (`PINNED = {"v2": "8336cebfe0f7"}`) and every pin is registered.
  - The prompt bytes match Class 9 (`SENT_FOR_NOTE = "bffd3203b1e2"`, `SENT_FOR_GOLDEN = "93b0d7304227"`).
  - Rewording the prompt changes the fingerprint. The fingerprint covers the reply keys and the families.
  - Braces in a note are sent as they are.
  - Settings must name `CURRENT`. Both an unregistered version and a registered one that is not current are refused.
  - A live call with no caller raises `MissingCaller`.
- `tests/test_provider_compare.py` (`regression`, 11 tests).
  - The incumbent scores (9/10, 7/7, 7/7, 9/10) match the recorded evaluation.
  - `northwind-lite` looks perfectly grounded (5/5) but has only 7 of 10 valid replies.
  - `northwind-pro` fails on region and retention. Only the incumbent passes.
  - Every candidate makes 10 calls with the same prompt.
  - The report is the same on a second run.
  - The text table labels what was measured and what was not.
  - The incumbent's price is not repeated in `providers.toml`.
  - A provider that never answers fails without dividing by zero.
  - `check_requirements` works on its own, and `MeteredClient` only counts.

## Docs & terminology

- `docs/terminology.md`: 13 new rows: Port, Adapter, Composition root, Dependency inversion, SOLID, ABC (abstract base class), Protocol, Prompt contract, Client contract tests, Trunk-based development, Merge conflict, ADR and RFC. Each points to where it lives in the code or docs.
- New docs: `docs/adr/0001-llm-client-port.md`, `docs/ports_and_adapters.md`, `docs/decision_documents.md` and `docs/branching_and_review.md` (see Added). `docs/adr/0000-template.md` is unchanged.
- `README.md`: the Class 10 section, the layout lines and the new check counts (see Changed).
- The two structure files, `StarterCode/Starter Folder Structure.txt` and `FinalCode/Final Directory Structure.txt`, list the trees. The final one includes the new modules, tests and docs.

## Teaching scratch scripts

All in `TeachingScripts/scratch/`. Most are meant to be run from a Class 10 tree as `python scratch/<name>.py`.

- `class_numbers.py`: before/after numbers for the closing table. It counts source files, tests, `call_model` defaults and where the SDK is imported in two trees.
- `prove.py`: runs pytest, rebuilds the evaluation and batch outputs, prints a short fingerprint of each, and compares them with a saved "before".
- `s2_audit.py`: reads the code like a stranger, with `ast` only. It reports long functions, who knows what (SDK, environment, defaults, files) and repeated names.
- `s3_inline_source.py`: a ten-line `RecordSource` written in the script. `judge.load_cases` accepts it as it is.
- `s4_abc_protocol.py`: ABC and Protocol side by side.
- `s4_lsp.py`: two fakes that both look like an `LlmClient`. Only one keeps the error promise.
- `s4_ocp.py`: adds an `AlwaysAbstain` provider in the script and touches no core file.
- `s4_wrong_shape.py`: the `runtime_checkable` trap. `isinstance` checks names, and mypy checks signatures.
- `s5_fake_source.py`: runs the application on fakes (one case, one note, one shipment, in memory) with no data folder.
- `s6_conflict.py`: makes a real merge conflict on one line of `settings.toml` in a throwaway repo.
- `s6_resolve.py`: finishes the merge that `s6_conflict.py` left open.
- `s6_flows.py`: ships the same three changes two ways in two throwaway git repos and prints each history.
- `s7_error_map.py`: a table of what each adapter does with each fault, from real runs.
- `s7_label_bug.py`: a prompt label that names no prompt. The starter accepts it, and the final stops at start-up.
- `s8_swap.py`: runs `python -m meridian_workbench` as recorded, live `northwind-lite` and live `northwind-pro`, changing only environment variables. Then it runs once with a vendor that answers 503, and checks that `rules.py` did not change.
- `review/README.md`: a review pack for a PR titled "Fall back to a second provider on timeout", to review with evidence.
- `review/pr_description.md`: the author's description. It claims "All checks pass locally" and adds `FallbackClient`, `default_client` and one test.
- `review/fallback.patch`: the change under review. Problems you can see in the patch:
  - `FallbackClient.complete` returns `.text` (a string) on success, not an `LlmReply`.
  - The catch-all puts `request.prompt[:40]` into the error message.
  - It turns every non-timeout error, including a retryable `LlmServerError`, into `LlmCallFailed`.
  - `fallback.py` has an unused `import os`.
  - It makes the core module `ai_client.py` import `providers`, which `test_architecture.py` forbids.
  - Its only test covers the timeout path.
- `review/probe_leak.py`: the reviewer's probe, to copy into `tests/test_probe_leak.py`. It checks that an unexpected failure does not carry the prompt, and that a normal reply comes back as an `LlmReply`.

## Notes

- **`vendor_sim.py` is labelled Class 10 but was already in the starter.** The README layout tags it "(Class 10)", and it is unchanged from the starter. In the starter its docstring already said `providers.py` uses it, though `providers.py` did not exist yet. `config/providers.toml` also already named `provider_compare.py`.
- **`llm_client.py` is listed twice in the README layout.** The old line ("one model call; SDK errors become our own names") was kept. A new line describes it as the bridge. The old line is now out of date.
- **The starter README count is off by one.** It says `69 source files`, but the starter has 70 `.py` files under `src/`, `tests/` and `app/` (counted). The final README's `82` matches the final tree.
- **mypy now targets a newer Python than the project.** `pyproject.toml` sets `[tool.mypy] python_version = "3.12"`. But `requires-python` is still `>=3.11`, CI (`.github/workflows/ci.yml`) still uses `python-version: "3.11"`, and the README still says Python 3.11 for local use and for Streamlit Cloud. Nothing in the class explains the change.
- **The architecture test does not cover `run_batch_with`.** The docs call `pipeline.run_batch_with` the application core. But `pipeline.py` is not in the `CORE` list of `test_architecture.py`, and it imports `file_adapters`, `providers` and `llm_client` at the top, because the composition root (`run_batch`, `main`) lives in the same file. `run_batch` also still defaults to `caller=call_model`.
- **Live golden and evaluation runs now stop.** `golden run` and `evaluation` in live mode raise `MissingCaller` (see Behaviour changes). The README documents only recorded use of these commands, so this is not covered there.
- **Northwind with the default model crashes at start-up.** With `MERIDIAN_LLM_PROVIDER=northwind` and the default model (`claude-haiku-5-5`), `build_client` calls `simulator_for("claude-haiku-5-5")`, and `NorthwindSimulator` raises `ValueError("behaviour must be 'lite' or 'pro'")`. `main()` catches only `IntakeError`, so this and `UnknownProvider` show as tracebacks. The README example sets `MERIDIAN_LLM_MODEL` too, which avoids it.
- **`.env.example` was not updated.** It does not mention `MERIDIAN_LLM_PROVIDER`.
- **`provider_compare.render` can crash on an unpriced model.** It formats `cost_assumed_usd` with `:>11.6f`, but `measure()` sets that value to `None` when a model has no price in `config/prices.toml`. All three default candidates have prices, so the default run is not affected.
- **Some names are now used only by tests, or not at all.**
  - `batch.batch_id_for` has no callers in `src/`, `tests/` or `app/`.
  - `file_adapters.SOURCE_NAMES` is defined but not used.
  - `loaders.py`, `reconcile.require_sources` and `sources.pull_lookups` are now used only by tests.
- **A test imports a package that is not pinned.** `tests/test_client_contract.py` (and `s7_error_map.py`) import `httpx2` directly. It is not in `requirements.txt` or `pyproject.toml`. It comes in as a dependency of `anthropic==1.15.0`: the package's installed metadata in another class folder says `Requires-Dist: httpx2<3,>=2.0.0`.
- **Two seams exist on purpose.** Two seams now exist side by side: `Caller` (prompt, settings → reply) and `LlmClient` (request → reply). The ADR records this as a trade-off. It also says "19 test functions in 8 files" still use the older `Caller` seam (not re-counted here).
- **No debug leftovers.** The new and changed source has no `breakpoint`, `pdb`, `TODO` or `FIXME` lines. The only new `print` is `provider_compare.main` printing its report. The Final tree has no stray files (`.DS_Store`, `__pycache__`, `.venv`, `.idea`, `outputs/`, `*.tmp`, egg-info).
