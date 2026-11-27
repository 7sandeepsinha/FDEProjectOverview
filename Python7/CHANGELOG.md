# Class 7 change log

**Version:** 0.5.0 → 0.6.0
**Starter:** `Python7/StarterCode/meridian_workbench` · **Final:** `Python7/FinalCode/meridian_workbench`

**Theme:** Tests as a safety net. Every check is marked by kind, no test needs a key or a network, every failure we saw gets a regression test, and CI runs it all on every pull request.

## Added
- `.github/workflows/ci.yml`: runs `ruff check .`, `mypy` and `pytest` on every pull request and every push to `main`, on Python 3.11, with no key and no network.
- `docs/testing_policy.md`: the five kinds of check (unit, contract, regression, e2e, capability), what runs where, why live model evaluation stays out of routine CI, and the evaluation floor (`structural_validity` 9, `category_correct` 7, `grounded` 7, `abstention_correct` 9).
- `tests/test_regressions.py`: one test per failure really seen, starting with digits from other scripts (such as Arabic-Indic `١٢`) being accepted as numbers.
- `tests/test_model_boundary.py`: each way a model reply can go wrong ends in one status and a bounded number of calls, using fake models.
- `tests/test_reconcile.py`: the books balance, the gate holds at its edge, and the same input gives the same files.
- `tests/test_properties.py`: a Hypothesis property test that normalising a status that is already normal changes nothing (idempotent).
- `tests/test_capability.py`: an evaluation floor that must always hold, plus a known gap (`test_g09_abstains_instead_of_inventing_a_quote`) marked `xfail(strict=True)`.
- `scratch/test_loop_demo.py` was removed from the starter. The stray `path/` folder was removed from the starter.

## Changed
- `parsing.py` and `contracts.py`: patterns use `[0-9]` instead of `\d`, because in Python `\d` also matches digits from other scripts. This is the fix behind the first regression test.
- `ai_client.py`: a model reply with `finish_reason == "refusal"` is not repaired, since asking again cannot turn a refusal into an answer. It becomes `INVALID_REPLY` with the fixed reason `the model declined to answer` (`MODEL_DECLINED`).
- `tests/conftest.py`: an autouse `no_network` fixture blocks `socket.connect`. A test that tries to reach the network fails at once and says why.
- Every test file is marked with its kind. Existing tests were updated to match.
- `pyproject.toml`: version 0.6.0. `README.md` has a "Tests and CI" section (markers, fake models, regression tests, guardrail, property, CI). The expected result is now `154 passed, 1 xfailed`.
- `docs/terminology.md`: added fixture, regression test, property-based test, fake model, CI, pull request, idempotent and capability case.
- `outputs/batches/B-866dbbe0ca3e/*`: regenerated run output.

## Note
- The final `ai_client.py` still contains two stray comment lines (`# new line added in master`, `# new line added in ftA`) left over from the branching and merge demo. They do nothing and can be deleted.
