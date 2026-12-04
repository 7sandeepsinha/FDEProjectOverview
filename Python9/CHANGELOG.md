# Class 9 change log — Make It Fast: Concurrency & Async

**Version:** 0.7.0 → 0.8.0
**Starter:** `Python9/StarterCode/meridian_workbench` · **Final:** `Python9/FinalCode/meridian_workbench`

**Theme:** Make the Workbench faster where it waits, without changing a trusted output. The rule of the class is "name the wait, then measure, then change". The three lookup pulls (notes, shipments, inventory) can now run on threads (the shipped setting is 3 workers), and each outcome is kept under its source name. In live mode the model questions of each batch are asked together on one event loop. A semaphore bounds the calls in flight, and a `RateGate` paces how many calls start each second. Skip, cache and cap decisions are made first, in plain Python and in case order. Then the calls run, and every answer is checked against its request. A process pool is shown for CPU-heavy work, but the pipeline does not use it. Setting `max_concurrency = 1` and `workers = 1` gives the Class 8 behaviour. Every wait in the class is SIMULATED (`simulated.py`). The README says the three sample-batch fingerprints are the same as before. A new test checks that the report bytes are the same at 1 and at 8 calls in flight.

All paths below are relative to `meridian_workbench/`, except the teaching scripts and the guide.

## Supplied in the starter

The teaching guide says the starter is "the finished Class 8 repository plus these three files". It also says nothing in the pipeline imports them. In the starter, no module, test or app file imported them (checked with grep).

- `src/meridian_workbench/cpu_work.py`: `note_signature(text, rounds=20_000)` runs SHA-256 `rounds` times over a note's text and returns 12 hex characters. It is a CPU-heavy stand-in, not a business rule. The only Starter → Final difference is three stray comment lines at the end of the starter copy (see Changed and Notes).
- `src/meridian_workbench/simulated.py` (unchanged): it contains only SIMULATED stand-ins.
  - `SIMULATED_PULL_SECONDS = {"notes": 0.30, "shipments": 0.40, "inventory": 0.25}` and `SIMULATED_MODEL_SECONDS = 0.04`.
  - `provider_limit(model)` reads the starts-per-second limit from `config/limits.toml`.
  - `note_id_of(prompt)` reads the note ID from a prompt.
  - `slow_model` (a blocking wait) and `async_slow_model` (an awaited wait). Both answer with `demo_model`.
  - `RateLimitedProvider(limit, window=1.0, wait=...)` raises `LlmRateLimited` when too many calls START in the window. It counts `accepted` and `rejected`.
  - `FlakyModel(faults, wait=0.0)` raises chosen errors for chosen note IDs, in turn, and counts calls per note.
- `config/limits.toml` (unchanged): a dated teaching assumption (`as_of = "2026-11-11"`). It gives `claude-haiku-5-5` a limit of `requests_per_second = 100`.
- `src/meridian_workbench/bench.py` was already in the starter, from Class 8. Class 9 extends it (see Changed).

## Added

### Source modules (`src/meridian_workbench/`)

- `sources.py`: pulls independent sources at the same time and keeps every outcome under its source name.
  - `PullOutcome` (frozen dataclass): `name`, `value`, `error` and `seconds`. `ok` is `True` when there is no error. `get()` returns the value or raises the original error.
  - `_timed(name, pull)` runs one pull. A failure becomes an outcome and never escapes into the pool.
  - `pull_sequential(pulls)` runs the pulls one after another. A failure is recorded, and the next pull still runs.
  - `pull_threaded(pulls, *, max_workers, timeout=None)` runs the pulls on a `ThreadPoolExecutor` and reads them with `as_completed`. The result uses the caller's names in the caller's order. A pull that misses `timeout` gets a `TimeoutError(f"{name}: no answer in {timeout}s")` outcome. The pool is shut down with `wait=False, cancel_futures=True`. The docstring says such a pull may still be running: "we stop waiting for it, we do not stop it".
  - `pull(pulls, *, workers, timeout=None)`: with `workers <= 1` it calls `pull_sequential`. Otherwise it calls `pull_threaded`.
  - `LOOKUPS = ("notes", "shipments", "inventory")`, the fixed order.
  - `_after(seconds, pull_one)` waits, then pulls. Only the demos and `bench.py` use it, to simulate a slow source.
  - `pull_lookups(data_dir, *, workers, timeout=None, delays=None, logger=None)` reads the three files with `load_notes`, `load_shipments` and `load_inventory`.
    - Every pull is logged as a `pull` event, with status `OK` or the error's class name and with `latency_ms`.
    - After that, the first failure in the fixed order is raised.
    - It returns `{name: (data, ledger)}`.
- `procs.py`: one CPU-heavy transform, on one process or on a pool of processes.
  - `signatures_sequential(texts, rounds)` is the reference: a plain loop over `note_signature`.
  - `signatures_parallel(texts, rounds, *, workers, chunksize=1)` gives the same list in the same order. It uses `ProcessPoolExecutor.map` with `partial(note_signature, rounds=rounds)`.
  - The docstring says to call it from code guarded by `if __name__ == "__main__":` on macOS and Windows.
- `aio.py`: small asyncio tools. The module docstring explains why no lock is needed: code between two awaits cannot be interrupted.
  - `K`/`T` type variables and the status names `OK`, `FAILED`, `TIMEOUT` and `CANCELLED`.
  - `JobOutcome(Generic[K, T])` (frozen dataclass): `key`, `status`, `value`, `error` and `seconds`.
  - `run_bounded(jobs, *, limit, job_timeout=None, overall_timeout=None)`. It returns one outcome per key, in the order of `jobs`.
    - An `asyncio.Semaphore(limit)` limits the jobs in flight. Waiting for a place is not counted in a job's time.
    - A job that raises is `FAILED`. A job that runs past `job_timeout` (`asyncio.timeout`) is `TIMEOUT`.
    - When `overall_timeout` passes, the jobs still running are cancelled and reported as `CANCELLED`. Finished outcomes are kept.
    - If the caller cancels, all tasks are cancelled and gathered, then the error is raised again.
    - `limit < 1` raises `ValueError`. Empty `jobs` returns `{}`, because `asyncio.wait` refuses an empty set. The guide calls this "a test caught a real bug".
  - `RateGate(per_second, clock=time.monotonic)` spaces out the starts of calls, one every `1/per_second` seconds. `wait()` awaits `asyncio.sleep` until the next start slot. `per_second = 0` switches the gate off.
- `async_ai.py`: asks the model about many notes at once, under a bound, and keeps every answer with its case. Its docstring says `get_suggestion` in `ai_client.py` "is untouched", and that it is the fallback.
  - `AsyncCaller = Callable[[str, Settings], Awaitable[LlmReply]]`.
  - The reasons `UNEXPECTED = "unexpected error: "` (followed by the class name, never the message) and `DEADLINE_REACHED = "not finished: the deadline for this batch passed"`.
  - `SuggestRequest(case_id, note)` and `Answer(request, suggestion, latency_ms)` (frozen dataclasses).
  - `threaded(caller, pool)` lets a blocking caller be awaited through `loop.run_in_executor`.
  - `AsyncGateway(settings, acaller, *, gate, logger=None, rng=None)`: the async door to the model.
    - It uses the same retry rule (`RETRYABLE`, `backoff_delay`) and the same trace and log line as `ModelGateway`, through the new `gateway.record_trace`.
    - Each attempt, including a retry, waits on the `RateGate` first.
    - `_once` wraps each attempt in `asyncio.timeout(settings.timeout_seconds)` and turns `TimeoutError` into `LlmTimeout`.
    - Any `BaseException`, including a cancellation, is recorded as the trace outcome. The trace never says OK for a failed call.
  - `plan_request(request, settings, cache, budget)` decides in plain Python, before any wait, in the Class 8 order: skip check, then cache, then the cap. It returns a finished suggestion, or `None` when a call is needed. Each request that needs a call takes its place from the cap here.
  - `ask(request, settings, gateway, cache, budget)` handles one call that already has its place.
    - Timeout, rate-limit and other `LlmError` failures become `UNAVAILABLE`, with the same reason texts as `get_suggestion`.
    - A refusal becomes `INVALID_REPLY` with `MODEL_DECLINED`.
    - A `NOT_JSON` reply gets one repair if the cap still has a place.
    - Only `OK` and `ABSTAINED` replies are cached.
  - `verify_alignment(requests, answers)` checks that answer n has the same `case_id` and `source_note_id` as request n. If not, it raises `ReconciliationError`: either `"{n} requests but {m} answers"` or `"answer {i} is for ..., but request {i} was ..."`.
  - `suggest_many(requests, settings, acaller, *, cache, budget, logger, limit, rng, overall_timeout)`: plan in order, run the waiting requests with `run_bounded`, fill the slots, then verify. It returns one `Answer` per request, in request order.
  - `_suggestion_of(outcome, request, settings)` turns any outcome into a suggestion. `CANCELLED` gives `DEADLINE_REACHED`. `FAILED` gives `unexpected error: <ClassName>`.
  - `suggest_batch(requests, settings, *, caller, acaller, cache, budget, logger)` is the door for non-async code. It makes a thread pool of `max_concurrency` threads, wraps the blocking `caller` with `threaded` when no `acaller` is given, and runs `suggest_many` under `asyncio.run`.

### Tests (`tests/`)

- `test_concurrency.py` (18 tests) and `test_async_ai.py` (15 tests). See [Tests](#tests).

### Docs (`docs/`)

- `concurrency.md`, "Waiting in parallel (Class 9)".
  - A table of which tool fits which wait: threads for a few independent waits, asyncio with a semaphore for many calls, a process pool for computing. For computing in threads it says "Nothing: it did not help".
  - Measured SIMULATED timings on a 5,000-row export (4,949 rows, 315 model calls): 14.27 s one by one, 13.65 s with only the sources together, 2.45 s at 8 in flight with no pacing, 4.99 s at 8 in flight with 80 starts per second. It also shows how the gain shrinks from 1 to 64 calls in flight.
  - What it costs. With no wait to hide, 8 in flight was slightly slower. Three source threads on local files gave no gain. A process pool was 3 to 5 times slower for tiny items and 2 times faster for 100,000 rounds per item. Peak memory did not change (22.2 to 22.4 MB).
  - How it fails, and the fallbacks (`max_concurrency = 1`, `workers = 1`).

## Changed

### Settings (`config/settings.toml`, `config.py`)

- `config/settings.toml`:
  - `[ai]` gets `max_concurrency = 8` and `requests_per_second = 80`. The comments say both are used in live mode only, that 1 means "the Class 8 way", that 0 turns pacing off, and that a cap on calls in flight is not a cap on calls per second. They also say to keep the rate below the limit in `config/limits.toml`.
  - A new `[sources]` section has `workers = 3` and `pull_timeout_seconds = 30.0`.
- `config.py`:
  - `Settings` gets `source_workers: int = 1`, `pull_timeout_seconds: float = 30.0`, `max_concurrency: int = 1` and `requests_per_second: float = 0.0`. The comment says "1 means one after another, exactly as before".
  - `load_settings()` reads them from `[sources]` and `[ai]` with those same defaults. A missing `[sources]` section is allowed.
  - There is no environment override for the new settings.

### Pipeline (`pipeline.py`)

- `run_intake(data_dir, settings, out_dir, logger=None, pull_delays=None)`: the three lookups are now read through `sources.pull_lookups`, using `settings.source_workers`, `settings.pull_timeout_seconds`, `pull_delays` and the run logger. Before, `run_intake` called `load_notes`, `load_shipments` and `load_inventory` one after another.
- New `_log_suggestion(logger, note, suggestion, latency_ms)`: the `suggestion` log line, moved out of `iter_results` unchanged. An abstain reason is still not logged.
- New `_latest_note(context)`: "the latest note wins", moved out of the loop.
- New `_results_one_by_one(...)`: the Class 8 loop, moved out of `iter_results`. Each call finishes before the next one begins.
- New `_results_together(batch, settings, caller, acaller, logger, cache, budget)`: the Class 9 path for one batch.
  - It builds every result first and collects a `SuggestRequest` for each case that needs interpretation.
  - It calls `suggest_batch`.
  - It attaches the answers in case order. Before it attaches one, it checks `case_id`. A mismatch raises `ReconciliationError("a suggestion for X reached Y")`.
- `iter_results(..., acaller=None)`:
  - The together path is used when there is a cache (live mode) and `settings.max_concurrency > 1`. Otherwise the one-by-one path is used.
  - With no budget given, the together path uses `CallBudget(0)`.
  - The cache is still flushed after every batch.
- `run_batch(data_dir, settings, caller=call_model, acaller=None, pull_delays=None)`: two new optional arguments, passed through to `run_intake` and `iter_results`. The docstring says they are for `bench.py` and the tests: "The pipeline itself never invents either." The batch-ID rules are unchanged.
- Imports: adds `async_ai` (`AsyncCaller`, `SuggestRequest`, `suggest_batch`), `sources.pull_lookups`, `CaseContext`, `CaseSuggestion`, `Mapping` and `Sequence`. `loaders` now gives only `iter_cases`.

### Model gateway (`gateway.py`)

- New module function `record_trace(settings, logger, prompt, purpose, attempts, outcome, reply, latency_ms) -> CallTrace`. It builds the `CallTrace` and writes the `model_call` log line. Its docstring says it is "Shared by the sync and async doors".
- `ModelGateway._record` now calls `record_trace` and appends the trace. The trace and log fields are the same as before, so the sync path does not change.

### Measuring (`bench.py`)

- The docstring lists the Class 9 flags.
- It imports `SIMULATED_PULL_SECONDS`, `async_slow_model` and `slow_model` from `simulated.py`.
- `run_once(data, mode, out=None, *, latency=False, native_async=False, **changes)`.
  - With `latency`, the caller is `slow_model` and the pull delays are `SIMULATED_PULL_SECONDS`.
  - With `latency` and `native_async`, the async caller is `async_slow_model`. Without `native_async`, the blocking model runs on threads.
  - Live mode calls `run_batch(data, settings, caller, acaller, delays)`. Recorded mode calls `run_batch(data, settings, pull_delays=delays)`.
- New flags: `--workers` (sets `source_workers`), `--concurrency` (`max_concurrency`), `--rps` (`requests_per_second`), `--latency` and `--native-async`.

### CPU stand-in (`cpu_work.py`)

- No code change. The starter copy ends with three comment lines (`## hash(abc) -> 1+2+3 -> 6`, `## hash(abc) -> 6`, `## hash(xyz) -> 75`) and no final newline. The final copy does not have them.

### Tests (`tests/conftest.py`)

- `settings_for` now also sets `max_concurrency=1`, `requests_per_second=0.0` and `source_workers=1`. Older tests keep the one-by-one behaviour. The docstring adds the concurrency controls, with the example `settings_for(max_concurrency=4)`.

### Project files

- `pyproject.toml`: `version` 0.7.0 → 0.8.0. Nothing else changed. `[tool.mypy] python_version` is still `"3.11"`.
- `README.md`:
  - The check line now says `220 passed, 1 xfailed` and `69 source files`.
  - Six new project-layout lines: `sources.py`, `procs.py`, `cpu_work.py`, `aio.py`, `async_ai.py` and `simulated.py`, each tagged "(Class 9)".
  - `config/` now lists `limits.toml`, and `docs/` lists `concurrency.md`.
  - A new section, "Waiting in parallel: threads, processes, asyncio (Class 9)", with six points and two `bench` commands.

## Removed

- No file was removed.
- Code that moved:
  - The inline `CallTrace` building and `model_call` log line in `ModelGateway._record` moved to `gateway.record_trace`.
  - The per-case loop and the `suggestion` log block in `iter_results` moved to `_results_one_by_one`, `_log_suggestion` and `_latest_note`.
  - `run_intake` no longer calls the three lookup loaders itself, and `pipeline.py` no longer imports `load_notes`, `load_shipments` or `load_inventory`.
- The three trailing comment lines in the starter's `cpu_work.py` are gone.

## Behaviour changes / outputs

- **Recorded runs: same outputs.** The README's expected run output is the same in both versions, including `batch B-1bf9b12a0999`. `sample_output/`, `fixtures/`, `golden/`, `data/` and `app/` are unchanged. The README says "On the sample batch the three fingerprints are the same as before." Recorded mode never uses the together path, because it has no cache.
- **Batch IDs do not change.** `source_workers`, `max_concurrency`, `requests_per_second` and `pull_timeout_seconds` are not in the rules that make the batch ID. So a batch finished at 1 call in flight is reused by a run at 8, and the other way round.
- **Live runs are concurrent by default.** The `Settings` defaults are off (1, 1, 0.0), but `config/settings.toml` turns them on: 8 calls in flight, 80 starts per second, 3 source workers. `python -m meridian_workbench` in live mode, and `bench` with no new flags, take the together path.
- **Source pulls.**
  - With `workers = 3` (the shipped value), the three lookups are read on threads in every mode, recorded included.
  - Each pull now writes a `pull` line to `run.log.jsonl`, so the log has three more lines per run.
  - All three pulls run, and are logged, before an error is raised. Then the first failure in the order notes, shipments, inventory is raised. In the starter, a failing notes file stopped the run before shipments was read.
  - `pull_timeout_seconds` applies only when `workers > 1`.
- **Model calls together (live, `max_concurrency > 1`).**
  - The skip check, cache and cap run first for a whole batch (`[run] batch_size`, 500 cases), in case order. Then only the notes that need a call are sent, at most `max_concurrency` at a time, paced by `RateGate(requests_per_second)`.
  - Retries also pass the gate.
  - Results are still written in case order.
- **Failures stay per case.** A timeout or a 429 after all attempts gives `UNAVAILABLE` with the same reason text as before. An unexpected exception in one case gives `UNAVAILABLE` with `unexpected error: <ClassName>`, and the other cases finish. `docs/concurrency.md` says the one-by-one path "would stop the run instead".
- **Mix-ups stop the run.** `verify_alignment` and the `case_id` check in `_results_together` raise `ReconciliationError`, an `IntakeError`, so `main()` prints `HALTED:`.
- **The cap with repairs.** In the together path, every first call takes its place from the cap before any call runs. A repair call gets only what is left (`docs/concurrency.md`: "A repair call uses what is left"). In the one-by-one path, a repair takes its place before the next case asks. With a tight cap and replies that need repair, the two paths can give the cap to different cases.
- **Same bytes at 1 and at 8.** `test_a_whole_batch_is_byte_identical_at_one_and_at_eight` runs a 600-row export at 1 and at 8 calls in flight. It checks that `attention_report.json`, `quarantine.csv` and `cost_report.json` are byte-identical.
- **`bench` can simulate waits.** `--latency` adds the simulated source and model waits, and the answers do not change. The guide's Friday-size run (20,000 rows, simulated) went from about 54 s to about 19 s, with the same 1,258 calls, the same cost and identical reports.
- **No new output file.**

## Tests

README before → after: `187 passed, 1 xfailed` and `Success: no issues found in 61 source files` → `220 passed, 1 xfailed` and `Success: no issues found in 69 source files`.

No existing test file changed except `tests/conftest.py` (see Changed). The two new files hold 33 tests, counted from the code. That matches 220 − 187 and the guide's "18 in `test_concurrency.py` and 15 in `test_async_ai.py`".

- `tests/test_concurrency.py` (`unit`, 18 tests).
  - Threads:
    - Each pull's answer stays under its own name, in the caller's order.
    - One failed pull does not hide the others.
    - A pull that misses the timeout is reported as a `TimeoutError` outcome, not dropped.
    - Four 0.1 s pulls finish in under 0.25 s.
    - One worker runs the pulls one after another.
    - `PullOutcome.get` returns the value or raises the error.
    - `pull_lookups` gives the same data and ledgers at 1 and at 3 workers.
    - A failed lookup raises the first failure in the fixed order (notes before inventory).
  - Processes:
    - `signatures_parallel` gives the same list, in the same order, as `signatures_sequential`.
  - Asyncio:
    - `run_bounded` never has more than `limit` jobs in flight (peak exactly 3 over 20 jobs) and keeps the key order.
    - A failing job is `FAILED`, and the others finish.
    - A job timeout is `TIMEOUT`.
    - An overall deadline keeps the finished work and marks the late job `CANCELLED` well before it would end.
    - A blocking `time.sleep` inside a coroutine makes four tasks run one after another.
    - `RateGate(50)` spaces six starts over at least 0.09 s.
    - An empty job set returns `{}`.
    - `RateGate(0)` never waits.
    - `load_settings()` gives `(3, 8, 80.0)` and `settings_for()` gives `(1, 1, 0.0)`.
- `tests/test_async_ai.py` (`unit`, 15 tests; the last one is also `e2e`).
  - Answers and the reference path:
    - 60 requests at 8 in flight, with a model that finishes in random order. Nothing is lost or doubled, and each answer stays with its case and note.
    - The concurrent path gives exactly the same `CaseSuggestion` objects as `get_suggestion` one by one, including skipped short notes.
    - Only eligible notes reach the model. A short note is `SKIPPED_SHORT` with mode `skipped`.
    - A cached success is reused (mode `cached`, no new call), and a new success is saved.
  - Retries, timeouts and rate limits:
    - `AsyncGateway` retries a timeout and a server error. The trace records 3 attempts with outcome `OK`.
    - A case that gets three 429s is `UNAVAILABLE` ("rate limited after 3 attempts"), and the other four are `OK`.
    - A stuck call hits `timeout_seconds` and becomes "model timed out after 3 attempts".
    - Calls in flight never pass the limit (peak exactly 5).
    - A semaphore alone still draws 429s from `RateLimitedProvider(limit=20, window=0.5)`. With `requests_per_second=30` there are none, and every case is `OK`.
  - The cap, errors and deadlines:
    - A cap of 3 over 6 requests gives the first three cases the calls. The rest get `CAP_REACHED`, with `used == 3` and `skipped_by_cap == 3`.
    - An unexpected `KeyError` in one case gives `unexpected error: KeyError` (the class, not the message), and the other cases are `OK`.
    - An overall deadline marks the slow case `DEADLINE_REACHED` and keeps the other three.
  - Alignment and the sync door:
    - `verify_alignment` catches a swapped answer and a missing answer.
    - `suggest_batch` runs the blocking `demo_model` on threads and keeps the order.
  - `e2e`: a whole 600-row batch is byte-identical at 1 and at 8 in flight. The test also checks that the reports hold model answers (from `demo_model`), so the comparison is not empty.

## Docs & terminology

- `docs/terminology.md`: 11 new rows. They are I/O-bound, CPU-bound, GIL, Thread pool, Process pool, Event loop, Coroutine, Semaphore, Rate limit, Cancellation and Partial result. Each points to where it lives (for example `pull_threaded`, `signatures_parallel`, `asyncio.run` in `suggest_batch`, `RateGate`, `JobOutcome` and `PullOutcome`).
- New `docs/concurrency.md` (see Added).
- `README.md`: the Class 9 section, the layout lines and the new check counts (see Changed).
- `Python9/Class9_Teaching_Guide.md` gives the full Starter → Final file list in its Appendix A. That list matches the diff, except that it leaves out `cpu_work.py`, whose only change is the removed comment lines.

## Teaching scripts

All in `Python9/TeachingScripts/`. The guide says to copy `scratch/*.py` into the project's `scratch/` folder (git-ignored) and run them from there. Per the guide, the `scratch/` scripts were rebuilt from the printed class script. `s6_compare.py`, `s7_same.py` and `s8_rate.py` were written to reproduce the script's numbers. `prove.py` is the Class 6/7 file.

### `basics/` (tiny warm-ups on "is a number even?")

- `b0_stopwatch.py`: the `time.perf_counter()` stopwatch used in every demo.
- `b1_wait_vs_compute.py`: waiting and computing, one by one and on four threads. Threads help only the waiting.
- `b2_futures.py`: `submit`, `as_completed`, `map` and `result(timeout)`, keeping the name with the future. One job fails on purpose.
- `b3_processes.py`: a process pool on pure computing, for heavy and tiny jobs, plus `partial`. It uses the `__main__` guard.
- `b4_async.py`: asyncio on the same job. It shows that a coroutine does not run until it is awaited, how `gather` compares with awaits one by one, and the blocking-call mistake. It also shows `asyncio.timeout` and a `Semaphore(2)`.
- `b5_keyed.py`: the quiet bug (answers beside the wrong question after `as_completed` and `zip`) and the fix, a keyed result.
- `b5b_generic.py`: `Generic` and `TypeVar`, with one `Box[T]` class.
- `b6_plan_run.py`: plan first, run second, verify last, with a cache and a cap of 3.
- `b7_gate.py`: a semaphore limits calls in flight, and a gate limits calls started per second. It compares `Semaphore(8)` alone with `Semaphore(8)` plus `Gate(50)`.
- `b8_bridge.py`: blocking code used from async code, through `run_in_executor` on a thread pool.

### `scratch/` (in-class demos on the Workbench)

- `prove.py`: runs pytest, the evaluation and a batch. It prints fingerprints of `evaluation_report.json` and of batch `B-866dbbe0ca3e`'s `attention_report.json` and `quarantine.csv`, and compares them with a saved "before".
- `s2_io_cpu.py`: eight wait jobs and eight `note_signature` jobs, one by one and on four threads.
- `s3a_lookups.py`: `pull_lookups` at 1 and 3 workers, on real files and then with the simulated source waits.
- `s3b_futures.py`: the four ways to wait for a thread pool, on three named pulls, one of which fails.
- `s4_procs.py`: `signatures_sequential` against `signatures_parallel` (2 processes, chunk 1 and chunk 50) at 100, 5,000 and 100,000 rounds.
- `s4b_startup.py`: what a process pool costs before it does any work, with `fork` and with `spawn`.
- `s5_async.py`: the event loop in five small steps, with clock waits.
- `s6_compare.py`: three ways to wait for three cases, one failing and one slow: `gather`, `TaskGroup` and `run_bounded` with a 0.3 s deadline.
- `s6_naive_zip.py`: the quiet bug on real `get_suggestion` calls. Pairing `as_completed` results with cases puts suggestions beside the wrong case. Reading the futures in submit order does not.
- `s7_same.py`: compares `attention_report.json`, `quarantine.csv` and `cost_report.json` of two output folders, byte for byte.
- `s8_rate.py`: a batch against `RateLimitedProvider` at (1, off), (8, off), (16, off) and (16, 80) calls in flight and starts per second. It counts the 429s, the usable and the rate-limited suggestions.
- `s8_timeout.py`: one note's call hangs for 0.6 s against a 0.1 s timeout, and the others finish. It shows the threads still alive afterwards and the calls the slow note really received.

## Notes

- **Leftover comments in the starter's `cpu_work.py`.** The starter copy ends with `## hash(abc) -> 1+2+3 -> 6`, `## hash(abc) -> 6` and `## hash(xyz) -> 75`, with no final newline. They are committed. The file is dated later than the rest of the starter (27 Nov against 10 Nov). They look like classroom scratch notes, and they do not describe what the function does. The final copy matches the version printed in the guide.
- **README tags the supplied files "(Class 9)".** `cpu_work.py` and `simulated.py` were in the starter, but the starter README did not list them, nor `config/limits.toml`. The final README adds them as "(Class 9)".
- **The starter README count was stale.** It says `61 source files`, but the starter has 63 `.py` files under `src/`, `tests/` and `app/` (counted). The difference is the two supplied modules. The final `69` matches the final tree.
- **The starter `simulated.py` docstring was ahead of the code.** It says "Only bench.py, the demos and the tests do" import it. In the starter nothing imported it. This becomes true only in the final.
- **The docs and the shipped `workers` value disagree.** `docs/concurrency.md` says to use `[sources] workers = 1` for local files, and the README says the gain on local files is small. But `config/settings.toml` ships `workers = 3`. The comment "used in live mode only ... Recorded runs ignore both" sits under `[ai]`. `[sources] workers` applies in recorded mode too.
- **A pull timeout is not a clean halt (from reading the code).** `pull_threaded` reports a missed deadline as the built-in `TimeoutError`, which is not an `IntakeError`. `run_batch` catches only `IntakeError`, so no `halted:` attempt is logged. `main()` would show a traceback instead of a `HALTED:` line. With `workers = 1`, no timeout applies.
- **Deadline code that the pipeline never reaches.** `suggest_batch` passes no `overall_timeout`, and `suggest_many` passes no `job_timeout` to `run_bounded`. So `DEADLINE_REACHED`, `CANCELLED` and `TIMEOUT` outcomes come up only in the tests and demos. If a `TIMEOUT` outcome did reach `_suggestion_of`, its reason would read `unexpected error: TIMEOUT`. The terminology row for Cancellation points to `run_bounded(..., overall_timeout=...)`, which only the tests and `s6_compare.py` use.
- **`procs.py` is teaching-only.** Only `tests/test_concurrency.py` and `s4_procs.py` use it. `cpu_work.note_signature` is also used by `s2_io_cpu.py` and `s4b_startup.py`. Nothing in the pipeline calls either, as their docstrings say.
- **A `print` in library code.** On each retry, `AsyncGateway.call` prints `attempt N failed (...); waiting X.XXs` to stdout. This is the same line `retry.call_with_retry` already printed, so it follows an existing pattern rather than being a leftover.
- **Private helpers are imported across modules.** `async_ai.py` imports `_status` and `_unavailable` from `ai_client.py`, and `test_async_ai.py` imports `_status`.
- **A small inefficiency.** `suggest_batch` always makes a `ThreadPoolExecutor`, even when an `acaller` is given and the pool is never used.
- **The README layout line for `bench.py` was not updated.** It still reads "measure one batch run: time, memory or cProfile (Class 8)". The new flags appear only in the Class 9 section's two commands.
- **Small test details.** `test_a_job_timeout_is_one_outcome_not_a_crash` compares with the string `"TIMEOUT"`, not the `TIMEOUT` constant. `test_a_timeout_is_retried_and_the_trace_says_how_many_attempts` takes a `tmp_path` it does not use. `get_suggestion_stub` is untyped (`# type: ignore[no-untyped-def]`). Several tests depend on timing. The guide warns that one can fail on a very slow machine.
- **A teaching script with the wrong number.** `b7_gate.py`'s docstring starts "Warm-up 6", the same number as `b6_plan_run.py`.
- **No debug leftovers in the final.** The new and changed source and tests have no `breakpoint`, `pdb`, `TODO` or `FIXME` lines. The final tree has no stray files (`.DS_Store`, `__pycache__`, `.venv`, `.idea`, `outputs/`, egg-info). The starter tree has local `.venv`, `.idea`, caches, `scratch/` and `path/` folders, which were left out of this comparison.
