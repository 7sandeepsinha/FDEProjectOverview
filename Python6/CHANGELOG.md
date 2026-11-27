# Class 6 change log

**Version:** 0.4.0 → 0.5.0
**Starter:** `Python6/StarterCode` · **Final:** `Python6/FinalCode`

**Theme:** Reusable building blocks. Repeated work (file I/O, timing, retry, tracing) moves into one shared place each. Results do not change: the evaluation report and the attention report are byte-identical before and after.

## Added
- `src/meridian_workbench/fileio.py`: `read_json`, `read_csv_dicts` and the `atomic_write` context manager. If a write fails halfway, the temporary file is removed and the old file is left as it was.
- `src/meridian_workbench/decorators.py`: `count_calls` (a class-based decorator that counts calls) and `retry_transient(...)` (retries only transient errors, keeps the wrapped function's name and docstring).
- `src/meridian_workbench/gateway.py`: `ModelGateway`, the one door to the model. Each call is timed, retried by the same rule, token-counted and recorded as a `CallTrace` (prompt hash, prompt version, model settings, attempts, latency, tokens). It never stores prompt, note or reply text.
- `src/meridian_workbench/retry_compare.py`: the same retry rule written with `tenacity`, used only by a comparison test. The pipeline does not import it, and `tenacity` was not adopted.
- `src/change_note.md`: the Class 6 change note (outcome, proof, deliberate changes, limits, ask).
- Scratch demos: `context_manager_demo.py`, `count.py`, `decorator_demo.py`, `decorator_demo_2.py`, `gateway_demo.py`, `stacking.py`, `tenacity_demo.py`, `trace_demo.py`, `hello.txt` and `Notes`.

## Changed
- `ai_client.py`: calls go through `ModelGateway` (`gateway.call(prompt)`, and `purpose="repair"` for repairs). The private `_ask` helper and the local `Caller` type are gone. JSON reads use `fileio.read_json`.
- `batch.py`: writes use `atomic_write`. The JSON text is built before the file is opened, so bad data fails before any file is touched.
- `loaders.py`, `golden.py`, `operator_view.py`: use `read_json` and `read_csv_dicts` instead of repeating `open` and `csv` code.
- `pipeline.py`: passes the `RunLogger` into `get_suggestion`, so live runs add one `model_call` line per model call to `run.log.jsonl`.
- `pyproject.toml`: version 0.5.0. `README.md` and `docs/terminology.md` document the new pieces: closure, decorator, context manager, transient error, gateway, call trace.
- Updated scratch files: `counter.py`, `decorator.py`, `functions.py`, `stopwatch.py`.

## Behaviour changes (deliberate)
- A write that fails halfway no longer leaves a `.tmp` file behind.
- Live runs log one extra `model_call` line per model call. It holds no note text.

## Proof
- Evaluation is unchanged. The attention report and quarantine file of the sample batch are byte-for-byte the same.
- Checks went from 83 to 114 passing. mypy and ruff are clean.
