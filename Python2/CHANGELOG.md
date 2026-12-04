# Class 2 change log — Your Workbench: Toolchain & Git Basics

**Version:** none → `0.1.0` (only the reference end state has a `pyproject.toml`)
**Starter:** `attention_report.py`, `data/` and `fixtures/` at the repo root · **Final (written in class):** `Python2/src/merdian_workbench/` · **Reference end state:** `Python3/Class3Init/`

**Theme:** Turn the one-file Class 1 script into a repository that a stranger can clone, install and run, and get the same answer. The class gives the code a `src/` package with one job per module, a private `.venv`, pinned packages in `pyproject.toml`, a `ruff` check, settings in `config/settings.toml` with an environment override, a `.env` / `.env.example` / `.gitignore` split for secrets, plain `assert` checks in `tests/`, Git (init, add, commit, push, clone, pull), a README for a "stranger test", and one door for the model (`ai_client.py`, recorded mode only). The rule and the report do not change: the expected output is `4 of 7 cases need attention` before and after.

`Python2/` has no starter/final pair, so this log uses three trees. Each section says which pair it compares.

- **Starter:** the repo-root `attention_report.py`, `data/cases.csv`, `data/notes.json` and `fixtures/recorded_responses.json`, all added in commit `f901e2e` ("Class 2 Python"). The instructor script (`Python2.pdf`, titled "Class 2 (Script) _v2") says the class starts from the Class 1 program plus a starter folder that "holds only data/ and fixtures/".
- **In class:** `Python2/src/merdian_workbench/` (`loaders.py`, `rules.py`, `results.py`, `pipelines.py`), also in `f901e2e`. It covers only part of Section 5 of the script (split the script into modules), and it is not finished (see Notes).
- **Reference end state:** `Python3/Class3Init/`, the folder Class 3 starts from. Its own text marks it as Class 2's output: `ai_client.py` says "Class 2 supports recorded responses only", `tests/check_rules.py` says "pytest arrives in Class 3", and `settings.toml` says "Live calls arrive in Class 3". Most of its files match the final files printed in `Python2.pdf` word for word. Some do not (see Notes). The "Final Directory after Class 2" that the PDF links to is not in the repo.

Section numbers are from the instructor script. The lecture page (`Python2/Class 2_ Pack your code so it arrives working.html`) calls them "stops" and uses the same 12 in the same order. Nothing was run for this log. What code "would" do comes from reading it.

## From one script to a package

Compared: starter `attention_report.py` → in-class `Python2/src/merdian_workbench/`.

Every function body that moved is unchanged. This was checked by diffing both trees with comments and blank lines removed.

| In `attention_report.py` | Where it went | What changed |
|---|---|---|
| `load_cases(path)` | `loaders.py` | Moved as is. `import csv` and `import json` moved with it. New module docstring "Read the raw case files." |
| `load_notes(path)` | `loaders.py` | Moved as is. |
| `days_overdue(promised_date_text, as_of)` | `rules.py` | Moved as is, docstring included. `from datetime import date` moved with it. |
| `needs_attention(case, as_of)` | `rules.py` | Moved as is, docstring included. It still reads `CLOSED_STATUSES`, but that constant did not move. |
| `build_result(case, note, as_of)` | `results.py` | Moved as is. New import: `from meridian_workbench.rules import days_overdue, needs_attention`. |
| `main()` | `pipelines.py` | Moved as is, including the two `assert` checks. |
| `DATA_DIR`, `OUTPUT_DIR`, `BATCH_DATE` | top of `pipelines.py` | Moved as is. `from pathlib import Path` moved with them. |
| `CLOSED_STATUSES` | nowhere | Not in any in-class file. |
| `run_self_checks()` | nowhere | Not moved, on purpose. The script says it comes back as `tests/check_rules.py` in Section 8. |
| `print(3 + "2")` (line 12) | dropped | |
| `run_self_checks()` and `main()` called at the bottom | dropped | `pipelines.py` has no `if __name__ == "__main__":` guard, and there is no `__main__.py`. |

- The in-class files add long teaching comments. They number the parts STEP 1 to STEP 6: settings and the rule (`pipelines.py`), read the files (`loaders.py`), the rule (`rules.py`), the verdict with evidence (`results.py`), and run everything (`pipelines.py`). STEP 5 (the self-checks) is named in a `rules.py` comment but is in no file.
- The comments point ahead: "Class 2, Section 1 shows this failing on purpose. Section 7 fixes it", "Class 2, Section 7 moves this into a settings file", and "Class 2 swaps these asserts for real errors". None of these comments are in the starter script or in the reference end state.
- File times suggest the order of the split: `loaders.py` 22:37, `rules.py` 22:39, `results.py` 22:40, `pipelines.py` 22:42 (26 October). These are last-modified times, so they are only a guide.

## Added

### In class (compared with the starter)

- `Python2/src/merdian_workbench/` with four modules: `loaders.py`, `rules.py`, `results.py` and `pipelines.py`.
- Nothing else. `Python2/` has no `__init__.py`, no `__main__.py`, no `config/` or `tests/`, no project files and no README.

### Reference end state (compared with the in-class package)

Paths are relative to `Python3/Class3Init/`.

- `src/meridian_workbench/__init__.py`: one line, `"""Meridian Case Intake Workbench."""`. Section 2 says it makes the folder a regular package, not a "namespace package".
- `src/meridian_workbench/__main__.py`: imports `main` from `meridian_workbench.pipeline` and runs it behind the `if __name__ == "__main__":` guard. This is what makes `python -m meridian_workbench` work.
- `src/meridian_workbench/config.py` (Section 7):
  - `PROJECT_ROOT = Path(__file__).resolve().parents[2]`, so paths start from the project, not from the folder you run in.
  - `load_settings()` calls `load_dotenv(PROJECT_ROOT / ".env")`, reads `config/settings.toml` with `tomllib` (opened with `"rb"`), and returns a dict: `data_dir`, `output_dir` and `fixtures_dir` (all under `PROJECT_ROOT`), `batch_date` (a `date`) and `ai_mode`.
  - `MERIDIAN_BATCH_DATE` overrides `[rules] batch_date`. `MERIDIAN_AI_MODE` overrides `[ai] mode`.
- `src/meridian_workbench/ai_client.py` (Section 11): the one place for model access.
  - `get_suggestion(note_id, settings)`: in `"recorded"` mode it returns the saved answer. Any other mode raises `NotImplementedError("AI mode '<mode>' arrives in Class 3. Use 'recorded' for now.")`.
  - `_read_recorded(note_id, fixtures_dir)` reads `fixtures/recorded_responses.json` and returns `responses.get(note_id)`.
  - Only `tests/check_ai_boundary.py` imports it. `pipeline.py` does not call it yet.
- `config/settings.toml`: `[paths]` (`data_dir`, `output_dir`, `fixtures_dir`), `[rules] batch_date = "2025-03-10"` and `[ai] mode = "recorded"`. Its first comment says settings change between runs and business rules do not live here.
- `tests/check_rules.py` (Section 8): `run_self_checks()`, rebuilt as a file of its own. It keeps the three Class 1 checks and adds two: a `CANCELLED` case must be `CLOSED`, and `days_overdue("2025-03-07", ...)` must be `3`. It uses plain `assert`, runs with `python tests/check_rules.py` and prints `All rule checks passed`.
- `tests/check_ai_boundary.py` (Section 11): `N-01` gives `ADDRESS_CONFIRMATION`, and its `evidence_span` is in the note text. `N-02` abstains (`issue_family` is `None`, `review_required` is `True`). The text of `rules.py` must not contain `ai_client`. It prints `AI boundary checks passed`.
- Data the Class 2 script does not mention: `data/shipments.csv`, `data/inventory.csv`, `fixtures/cases_bad_rows.csv`, `golden/golden_set.json`, and five more recorded answers (`GN-06` to `GN-10`). No code in `Class3Init` reads them. They look staged for Class 3 (inferred).

## Changed

Compared: in-class `Python2/src/merdian_workbench/` → reference `Python3/Class3Init/src/meridian_workbench/`. Code was compared with comments removed. The reference has none of the teaching comments.

- `loaders.py`: same code.
- `rules.py`:
  - New module docstring: "Deterministic attention rules. Python decides this, never the model."
  - `CLOSED_STATUSES = {"DELIVERED", "CANCELLED"}` is defined here. The script says it stays in `rules.py` because it is a business rule, not a setting.
  - The `needs_attention` docstring is now just "Return (flag, reason)." The "Python decides" sentence moved to the module docstring.
- `results.py`: new module docstring "Build one evidence-backed result per case." Same code.
- `pipelines.py` → `pipeline.py`:
  - Renamed. New docstring "Run the Meridian attention report from start to finish."
  - New imports: `json`, `load_settings` from `config`, `load_cases` and `load_notes` from `loaders`, and `build_result` from `results`.
  - `DATA_DIR`, `OUTPUT_DIR` and `BATCH_DATE` are gone. `main()` calls `load_settings()` and uses `settings["data_dir"]`, `settings["batch_date"]` and `settings["output_dir"]`.
  - New `if __name__ == "__main__": main()` guard.
  - The two `assert` checks stay. The script's version raises `ValueError` instead (see Notes).
- Output. The script and the lecture page show the same output before and after the split: four `OVERDUE_NOT_CLOSED` lines (C-1002 3 days, C-1004 2, C-1005 4, C-1006 2), then `4 of 7 cases need attention`. With `MERIDIAN_BATCH_DATE=2025-03-13` the script expects five cases, adding `C-1003: OVERDUE_NOT_CLOSED (1 days)`. Not re-run here.

## Toolchain & project files

Compared: starter and in-class (no project files at all) → reference `Python3/Class3Init/`, checked against the files printed in `Python2.pdf`.

- `pyproject.toml`: the same as the script. It has `name = "meridian-workbench"`, `version = "0.1.0"`, `requires-python = ">=3.11"`, `dependencies = ["python-dotenv==1.0.1"]` and `dev = ["ruff==0.6.9"]`. Packages are found in `src`. `ruff` gets `line-length = 100`, `src = ["src", "tests"]` and `select = ["E", "F", "I"]`. The lecture page shows a shorter copy, without `description` and without the ruff `src` line.
- `requirements.txt`: three lines: `-e .`, `python-dotenv==1.0.1` and `ruff==0.6.9`. The script and the lecture page teach one line, `-e .[dev]`, so that every version lives only in `pyproject.toml`.
- `.gitignore`: the same as the script: `.venv/`, `.env`, `outputs/`, `__pycache__/`, `*.pyc`, `*.egg-info/`, `.ruff_cache/`, `.vscode/` and `.DS_Store`.
- `.env.example`: commented-out `MERIDIAN_BATCH_DATE`, `MERIDIAN_AI_MODE` and `MERIDIAN_LLM_MODEL=claude-haiku-5-5`, then an empty `MERIDIAN_LLM_API_KEY=` that is not commented out, labelled "Needed only when MERIDIAN_AI_MODE=live". The script's version has no model line and keeps the key line commented out, as a "Placeholder for Class 3".
- `README.md`: What this is, Requirements, Set up (macOS/Linux and Windows), Run with expected output, Check, Settings, live model, Golden set and Project layout. It is byte for byte the same as `Python3/Class3final/README.md`, so it describes Class 3, not Class 2 (see Notes).
- The class environment. `Python2/.venv` is not in git. It was made with Python 3.14.7. It holds `python-dotenv` 1.0.1, the pinned version, and `ruff` 0.17.2, not the pinned 0.6.9. Its `REQUESTED` marker shows `ruff` was named in a pip command, not pulled in as a dependency. The project is not installed in it (no editable install). A `.ruff_cache/0.17.2/` folder inside `Python2/src/merdian_workbench/` shows `ruff` was run there. A second `.venv` at the repo root, also Python 3.14.7, holds only `pip`.
- Git. The class teaches `git config`, `git init -b main`, `git status`, `git check-ignore -v .env`, `git add`, `git commit`, `git remote add`, `git push -u origin main`, `git clone` and `git pull`, all on a learner repo called `meridian-workbench`. That repo is not here. This course repo has one commit for the class, `f901e2e`. None of the script's example commit messages ("Create reproducible Meridian Workbench V0", "Add README with setup and run steps", "Add AI boundary with recorded responses") appear in its history.

## Notes

- **The package folder is spelled `merdian_workbench`.** The script, the lecture page and the reference all use `meridian_workbench`. `results.py` imports from `meridian_workbench.rules`, which this folder does not provide.
- **`pipelines.py` vs `pipeline.py`.** The in-class file name is plural. The script, the lecture's module map, the reference and its `__main__.py` (`from meridian_workbench.pipeline import main`) all use `pipeline.py`.
- **No `__init__.py` or `__main__.py` in class.** Without `__init__.py` the folder is a namespace package, which Section 2 warns against. Without `__main__.py`, `python -m` cannot start it. `Python2/` also has no `pyproject.toml`, so the package cannot be installed.
- **The in-class package would not run as committed.** From reading, not running:
  - `pipelines.py` imports only `Path`, but it uses `date`, `json`, `load_cases`, `load_notes` and `build_result`. `BATCH_DATE = date(2025, 3, 10)` runs at import, so importing the module would stop with a `NameError`.
  - `rules.py` uses `CLOSED_STATUSES`, which no in-class file defines.
  - `results.py` imports from `meridian_workbench`, which does not match the folder name.
  - The class seems to have stopped partway through Section 5 (inferred). Nothing from Section 5 Step 2 onward is in `Python2/`.
- **The starter script is not quite the Class 1 final that the PDF describes.** The PDF says the class starts from `attention_report.py` "with main and the if __name__ guard". The repo-root file has no guard. It calls `run_self_checks()` and `main()` at the bottom. Line 12 is `print(3 + "2")`, which raises a `TypeError` as soon as the file runs, before any file is read. The lecture's traceback (`line 115 ... main()`, `line 85, in main`, `line 14, in load_cases`) matches this file with line 12 removed. So that line was likely added later, perhaps as an error demo (inferred). The file also uses CRLF line endings.
- **The reference end state is close to the script's final files, but not the same.**
  - `pipeline.py` keeps the two `assert` checks. The script's Section 5 replaces them with `raise ValueError("Every case must produce exactly one result.")` and `raise ValueError("Case IDs must be unique.")`, because `python -O` skips asserts.
  - `ai_client._read_recorded` returns `responses.get(note_id)`, so a note with no recording gives `None`. The script's version raises `KeyError("No recorded response for <id> in recorded_responses.json")`.
  - `check_ai_boundary.py` only checks that the text `ai_client` is not in `rules.py`. The script's version starts a fresh Python, imports `meridian_workbench.rules`, and checks that `meridian_workbench.ai_client` did not load with it. That also catches an import through another module, which the text check misses.
  - `requirements.txt` and `.env.example` also differ (see Toolchain & project files).
- **The reference README is Class 3's.** It is the same file as `Class3final/README.md`. It mentions `pytest`, `mypy` and `26 passed`, a golden set, `docs/`, `llm_client`, shipment and inventory records, and a live model. Its expected output includes `suggestion (recorded): ...` lines. But `Class3Init`'s `pipeline.py` never calls `ai_client`, so it would print only the four case lines and the count (inferred from reading). `requirements.txt` has no `pytest` or `mypy`, and there is no `docs/` folder or `golden/scoring_baseline.csv`.
- **`.env.example` names variables that nothing reads.** `Class3Init/.env.example` lists `MERIDIAN_LLM_MODEL` and `MERIDIAN_LLM_API_KEY`, but `config.py` reads only `MERIDIAN_BATCH_DATE` and `MERIDIAN_AI_MODE`.
- **What commit `f901e2e` holds.** It adds the four in-class modules, the lecture page, `Python2.pdf`, `Python2/.DS_Store`, the root `attention_report.py`, `data/`, `fixtures/` and `outputs/attention_report.json`, and updates the root `.DS_Store`. It does not add `Meridian-Session2-4.html`. That file came in `3cab02f` ("Class 5 Data DeepDive"). It is an instructor runbook for "Classes 2–5 labs" built on a different exercise (`cases.json`, `policy.md`, `app.py`), not on this code.
- **Files the class says never to commit are committed.** The repo has no `.gitignore`. `outputs/attention_report.json` (7 rows, 4 flagged, batch date `2025-03-10`) is tracked, and so are `.DS_Store` files (this commit adds `Python2/.DS_Store` and changes the root one). Both `.venv` folders stay out of git only because Python's `venv` writes its own `.gitignore` (`*`) inside each one.
- **The lecture page's opening sample says `OVERDUE`.** Its first panel shows `C-1002: OVERDUE (3 days)`. The real reason code, used everywhere else on the page and in the code, is `OVERDUE_NOT_CLOSED`.
- **Root `data/` and `fixtures/` match the reference.** `cases.csv` is the same (the root copy has no final newline). `notes.json` has the same three notes, laid out differently. `recorded_responses.json` has the same `N-01` to `N-03` answers, and the reference adds `GN-06` to `GN-10`.
