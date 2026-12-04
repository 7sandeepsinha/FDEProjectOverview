# Change note: reusable building blocks (Class 6)


**Outcome:** Timing, retry, token counting and tracing for model calls, and reading and writing files, now live in one place each. Adding a second model or data source no longer means copying that code.


**What changed**
- Every model call now goes through one gateway: timed, retried by one rule, token-counted and traced.
- File reading and safe writing are written once in `fileio.py`.


**What did not change, and the proof**
- Evaluation is the same: eval-6fb4ed4a, structural_validity 9 of 10, category_correct 7 of 7, grounded 7 of 7, abstention_correct 9 of 10.
- The attention report and the quarantine file of the sample batch are byte-for-byte the same (fingerprints c31809186d1b and 2925b31c9343).
- Checks: 83 before, 114 after. mypy and ruff are clean.


**Deliberate changes**
- A write that fails halfway now leaves no `.tmp` file (it used to).
- Live runs add one `model_call` line per model call to the run log. It holds a prompt hash, prompt version, model settings, attempts, time and token counts. It does not hold note text.


**Limits and risks**
- The fingerprints cover recorded runs. The new log lines are covered by tests with a fake model, not by a live key.
- `tenacity` was compared and not adopted.


**Ask:** Approve using the gateway for the second model, first tested with a fake caller, then on a small live batch