# Terminology agreement

Agreed between the Workbench engineer and the Meridian ops lead. If a word in the code or a report
does not match this page, the page wins and the code gets fixed.

| Term | Meaning | Where it lives |
| --- | --- | --- |
| Case | One customer problem about one order. One row in `cases.csv`, identified by `case_id`. | `SupportCase` |
| Evidence | Words or records from a source that back a statement. A note's text is evidence. A model's opinion is not. | `SourceEvidence` |
| Source-of-truth fact | A value read from a source file and never changed by the program: `case_id`, `order_id`, `order_status`, `promised_date`, shipment and inventory values. | `SupportCase`, `ShipmentInfo`, `InventoryInfo` |
| Ledger | The books for one source file: rows read, rows accepted, rows quarantined. They must balance. | `Ledger` |
| Quarantine | A row or note set aside with a category and a reason. Nothing is deleted. | `RejectedRecord`, `quarantine.csv` |
| Decision | A result the Python rules compute from facts: needs attention or not, the reason, days overdue. | `AttentionDecision` |
| Suggestion | What a model proposes after reading a note. It has a status, always keeps its `case_id` and `source_note_id`, and is never written back into a fact. | `CaseSuggestion` |
| Batch | The work for one set of input files, one date and one set of rules. It has a stable ID. | `batch_id_for` |
| Attempt | One run of a batch. Each attempt has its own ID and a line in `attempts.log`. | `new_attempt_id` |
| Closure | A function that remembers variables from the function it was made inside. | `decorator`, `wrapper` in `retry_transient` |
| Decorator | A function that takes a function and returns a wrapped version of it. Written with `@name` above the `def`. | `count_calls`, `retry_transient` |
| Context manager | An object for a `with` block. It sets something up on the way in and always cleans up on the way out, even after an error. | `atomic_write`, `timed` |
| Transient error | A failure that may pass if you wait and try again: a timeout, a 429, a 5xx. Bad data and a missing key are not transient. | `RETRYABLE` |
| Gateway | The single place every model call goes through, so timing, retry and logging are written once. | `ModelGateway` |
| Call trace | A record of one model call that holds hashes, versions, counts and times, never text. | `CallTrace` |
| Fixture | A piece of test set-up that pytest builds for a test that asks for it by name, and tidies up afterwards. | `settings_for`, `data_dir`, `cases_file` in `tests/conftest.py` |
| Regression test | A test written for a failure we have really seen, so it cannot come back unnoticed. | `tests/test_regressions.py` |
| Property-based test | A test that states something that must always be true, and lets a tool try many inputs to break it. | `tests/test_properties.py` |
| Fake model | A stand-in for the model that gives scripted replies, so tests need no key and no network. | `scripted` in `tests/fakes.py` |
| Continuous integration (CI) | A service that runs the checks automatically on every change, on a clean machine. | `.github/workflows/ci.yml` |
| Pull request | A proposed change, shown with its description and its check results, to be reviewed before it is merged. | `.github/pull_request_template.md` |
| Idempotent | Doing it twice gives the same result as doing it once. | `parse_status` on a status that is already normal; a rerun of the same batch |
| Capability case | A harder case that the system may not pass yet. A known gap is marked `xfail(strict=True)`, so CI tells us the day it starts to pass. | `test_g09_abstains_instead_of_inventing_a_quote` |
| I/O-bound | A job whose time goes to waiting for a network or a disk. More waiting at once makes it faster. | the three source pulls, one model call |
| CPU-bound | A job whose time goes to computing. Only more cores make it faster. | `note_signature` in `cpu_work.py` |
| GIL | The lock that lets one thread at a time run Python code in one process. A waiting thread lets it go; a computing thread does not. | why threads speed up pulls but not parsing |
| Thread pool | A fixed set of threads that take jobs from a queue. `submit` gives a future; `map` gives results in submit order; `as_completed` gives them in finish order. | `pull_threaded` in `sources.py` |
| Process pool | A set of separate Python processes. Each has its own GIL, and every argument and result is pickled. | `signatures_parallel` in `procs.py` |
| Event loop | The one thread that runs every task of an asyncio program, one at a time, switching at each `await`. | `asyncio.run` in `suggest_batch` |
| Coroutine | What calling an `async def` gives back. It does nothing until it is awaited or made into a task. | `ask` in `async_ai.py` |
| Semaphore | A counter that lets at most N tasks into a block at once. It limits work in flight, not starts per second. | `asyncio.Semaphore` in `run_bounded` |
| Rate limit | A provider's cap on how many calls may start in a window of time. A 429 means you passed it. | `RateGate`, `config/limits.toml` |
| Cancellation | Stopping a task at its next `await`. A thread cannot be cancelled from outside; a timeout stops the waiting, not the work. | `run_bounded(..., overall_timeout=...)` |
| Partial result | The outcomes that finished, kept and named, when others failed or were cancelled. | `JobOutcome`, `PullOutcome` |
| Port | A small promise the core writes in its own words: what it needs from the outside, and nothing more. | `RecordSource`, `ReportSink`, `RunJournal`, `LlmClient` in `ports.py` |
| Adapter | Code outside the core that keeps a port's promise with a real thing: a file, a folder, a vendor SDK. | `CsvFileSource`, `FolderStore`, `AnthropicAdapter`, `NorthwindAdapter` |
| Composition root | The one place that chooses the adapters and hands them to the core. | `run_batch`, `main` in `pipeline.py` |
| Dependency inversion | The core depends on a promise it owns, and the outside code depends on that promise too. The core never imports the outside code. | `tests/test_architecture.py` |
| SOLID | Five habits for code that is easy to change: one reason to change, open to extension, substitutable, small interfaces, depend on promises. | `judge.py` and `loaders.py`, `ports.py` |
| ABC (abstract base class) | A base class that cannot be used until its abstract methods are written. It can hold shared code. | `ProviderAdapter` |
| Protocol | A shape a class can have without inheriting from anything: name and method signatures. Checked by mypy. | `LlmClient`, `RecordSource` |
| Prompt contract | A versioned prompt: the words sent, the keys expected back, and a fingerprint that changes when either does. | `PromptContract`, `tests/test_prompt_contract.py` |
| Client contract tests | One set of checks that every adapter for a port must pass. | `tests/test_client_contract.py` |
| Trunk-based development | Short branches merged into one always-working `main`. | `docs/branching_and_review.md` |
| Merge conflict | Two changes to the same lines that git cannot combine. A person decides. | `docs/branching_and_review.md` |
| ADR | A one-page record of one decision: context, decision, alternatives, trade-offs, consequences. | `docs/adr/0001-llm-client-port.md` |
| RFC | A proposal sent for comment before a decision is made. | `docs/decision_documents.md` |
| Driver | The process that builds the plan and collects small results. | `docs/spark_slice.md` |
| Executor | A worker that runs tasks on partitions of the data. | `docs/spark_slice.md` |
| Partition | One slice of a DataFrame. One task works on one partition. | `scratch/s2_driver.py` |
| SparkSession | The entry point to Spark: it reads, plans and writes. | `src/meridian_workbench/spark/session.py` |
| Lazy transformation | A step that adds to the plan and runs nothing. | `scratch/s5_lazy.py` |
| Action | A step that runs the plan: `count`, `show`, `collect`, a write. | `scratch/s5_lazy.py` |
| Shuffle | Moving rows between partitions, for example for a window. It shows as `Exchange` in the plan. | `scratch/s5_lazy.py` |
| Parquet | A typed, compressed, column-oriented file format that carries its own schema. | `history/cases_2024.parquet` |
| UDF | A user-written function that Spark calls row by row. Slower than a native expression. | `scratch/s6_udf.py` |
| Parity | Python and Spark give equal identifiers, mappings, counts and reasons on the same input. | `src/meridian_workbench/spark/parity.py` |
| Review candidate | A flagged case with a usable note, prepared for a model call that happens elsewhere. | `outputs/spark/review_candidates/` |
| Pipeline job | One class with named stages (read, validate, transform, join, quality_check, write) that takes declared inputs and writes declared outputs. | `src/meridian_workbench/spark/job.py` |
| Declared contract | The inputs, schemas, grain, identifiers, outputs and thresholds written down before the run. | `config/pipeline.toml`, `spark/job_config.py` |
| Grain | What one row means. Here: one row per `case_id`. | `spark/job_config.py` |
| Batch id and attempt id | The batch id names the input files and date; the attempt id counts tries of that batch. | `outputs/pipeline/<batch>/attempts.jsonl` |
| Tie-break | A second sort key so that equal values still sort the same way every time. | `spark/joins.py` |
| Join amplification | A join that returns more rows than went in, because the right side has repeats. | `spark/quality.py` |
| Quality gate | Checks with a severity (block, warn, info) that decide whether a run may go on. | `quality_report.json` |
| Quarantine | Rows kept out of the curated tables, each with a reason. | `outputs/pipeline/<batch>/current/quarantine/` |
| Idempotent run | Running the same batch again gives the same counts, ids and content hashes. | `spark/rerun_check.py` |
| Content hash | A fingerprint of the rows in a table, sorted, not of the files. | `run_files.py` |
| Rules version | A fingerprint of the rules that can change an output without the input changing. | `manifest.json` |
| Publish gate | A held-out evaluation plus run limits that decide PUBLISHED or HELD. | `config/quality.toml`, `publish.py` |

## Rules we agreed

1. Only a source file can change a fact. A suggestion never does.
2. A suggestion that quotes evidence must quote it exactly from the note.
3. When a note does not say what the problem is, the right answer is to abstain and ask for review.
4. "Needs attention" is decided by the rules, never by the model.
5. Every source row is either accepted or quarantined with a reason. There is no third outcome.
6. A model that is unavailable gives the status UNAVAILABLE. The program never fills the gap with an invented answer.
