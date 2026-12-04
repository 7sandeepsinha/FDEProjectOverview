# Testing policy

What runs where, what a failure means, and how a failure becomes a permanent check.

## The five kinds of check

| Kind | Marker | The question it asks | Example |
|---|---|---|---|
| Unit | `unit` | Does this one function or class do its job? | `parse_units("14")` is 14 |
| Contract | `contract` | Does this record, reply or log line have the promised shape? | A reply with an unknown key is refused |
| Regression | `regression` | Has a failure we already saw come back? | `parse_units("١٢")` is refused |
| End to end | `e2e` | Does a whole run, from files in to files out, behave? | The same input gives the same files |
| Capability | `capability` | Can the system do this harder thing yet? | G-09 should abstain instead of inventing a quote |

## What runs where

| Where | What runs | Key or network needed? |
|---|---|---|
| Every pull request (CI) | `ruff check .`, `mypy`, `pytest` with fake models and recorded replies | No. A test that tries to reach the network fails at once |
| On your machine, any time | The same, or one kind: `python -m pytest -q -m regression` | No |
| By hand, on a branch, not in CI | A live evaluation: set `MERIDIAN_AI_MODE=live` and run `python -m meridian_workbench.evaluation` | Yes. At most 10 notes, and at most 6 calls for each (3 attempts, plus a repair that can also take 3), so at most 60 calls |

Routine CI stays free of keys and networks because a check that sometimes fails for reasons outside our code teaches the team to ignore red.

## Regression suite and capability cases

- The regression suite should pass 100 percent of the time. A failure blocks the merge.
- A capability case is allowed to fail while we are still learning. We mark it `xfail(strict=True)` with a reason. If it starts to pass, CI turns red on purpose, so we notice, remove the marker and raise the floor.
- The floor for the recorded evaluation is `structural_validity` 9, `category_correct` 7, `grounded` 7 and `abstention_correct` 9. It can go up. It never goes down without a written reason.

## How we grade a model's answer

1. **Deterministic graders first.** Is the label in the allowed list? Is the quote in the note? Did it abstain when it should? Code answers these the same way every time. This is all that the Workbench uses for a score today.
2. **A rubric or a judge second, and only if needed.** Some things code cannot check, such as whether a summary is clear. A model that grades with a written rubric may help, but only after its grades have been compared with people's grades on the same cases.
3. **A human where judgement remains.** `golden/scoring_baseline.csv` is where a person scores the golden set by hand. Their scores are the calibration for anything automatic.

## Every confirmed failure becomes a check

One row for each failure, and one of three outcomes: a test, an evaluation case, or a guardrail.

| Failure | Where it was found | Kept out by | Kind |
|---|---|---|---|
| Digits from other scripts were read as numbers (`١٢` became 12) | Ingestion | `tests/test_regressions.py` (units, amounts and dates) | Test, then a fix to the patterns |
| A case ID with other-script digits passed the contract | Contract | `test_a_case_id_with_other_script_digits_is_quarantined` | Test, then a fix to the patterns |
| A refusal triggered a pointless repair call | Model boundary | `test_a_refusal_is_not_repaired_and_is_never_saved` | Guardrail in `get_suggestion` |
| A quote that is not in the note (G-09) | Model boundary | `invalid_reasons` in the evaluation report, and `test_g09_abstains_instead_of_inventing_a_quote` | Evaluation case, expected to fail |
| A failed write left a `.tmp` file | Ingestion | `tests/test_fileio.py` | Test, then `atomic_write` |
| A reply that was cut off | Model boundary | `malformed-output` in `tests/test_model_boundary.py` | Test |
