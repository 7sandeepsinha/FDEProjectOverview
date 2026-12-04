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

## Rules we agreed

1. Only a source file can change a fact. A suggestion never does.
2. A suggestion that quotes evidence must quote it exactly from the note.
3. When a note does not say what the problem is, the right answer is to abstain and ask for review.
4. "Needs attention" is decided by the rules, never by the model.
5. Every source row is either accepted or quarantined with a reason. There is no third outcome.
6. A model that is unavailable gives the status UNAVAILABLE. The program never fills the gap with an invented answer.
