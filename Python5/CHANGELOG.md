# Class 5 change log

**Version:** 0.3.0 → 0.4.0
**Starter:** `Python4/FinalFiles` (Class 4 final code) · **Final:** `Python5/Code`
(Python5 has no separate StarterCode folder, so the previous class's final code is the baseline.)

**Theme:** Data contracts, structured logs, a run report, an evaluation report and an operator screen.

## Added
- `src/meridian_workbench/contracts.py`: Pydantic data contracts (`CaseContract`, `ShipmentContract`, `InventoryContract`, `SuggestionContract`), `validate_record`, `describe_errors` and `freshness`.
- `src/meridian_workbench/logs.py`: `RunLogger` (one JSON object per line in `run.log.jsonl`), `redact`, `timed` and `read_events`.
- `src/meridian_workbench/report.py`: `build_run_report`, which writes `run_report.json` with a count for every outcome.
- `src/meridian_workbench/evaluation.py`: a repeatable evaluation report for the golden set (`eval_set_version`, `reason_code`, `evaluate`).
- `src/meridian_workbench/operator_view.py`: plain functions behind the operator screen (find and load batches, headline, halt reason, hide raw text, check password). No Streamlit in this file, so tests are simple.
- `app/streamlit_app.py` and `app/requirements.txt`: the Streamlit operator screen.
- `docs/data_contract.md`, `docs/deploy_checklist.md`, `docs/readout_template.md`.
- `sample_output/`: a sample batch and `evaluation_report.json`.
- Fixtures: `cases_contract_failures.csv`, `cases_failures.csv`. `cases_failure.csv` was removed.
- Tests: `test_contracts.py`, `test_logs_report.py`, `test_operator_view.py`, `test_repair_evaluation.py`.

## Changed
- `loaders.py`: every record is checked against its contract. A contract failure is quarantined as the new `CONTRACT` category, separate from `MALFORMED`.
- `ai_client.py`: model replies are validated strictly with `SuggestionContract`, which checks shape, values and source. A reply that is not JSON gets one repair prompt (`build_repair_prompt`), which asks for format only.
- `pipeline.py`: `run_intake` and `process_cases` take a `RunLogger`. They log intake, suggestion, rerun, halt and report events. They write `run_report.json`, and the printed summary adds a `run report:` line.
- `errors.py`: new `ContractViolation`. `domain.py`: new `RejectCategory.CONTRACT`.
- `config.py` and `config/settings.toml`: new `max_scan_age_days` (a `[contracts]` section).
- `pyproject.toml`: added `pydantic==2.9.2`, an optional `app` extra (`streamlit==1.40.2`) and the pydantic mypy plugin. Ruff and mypy now cover `app/`.
- `requirements.txt`, `.env.example`, `.gitignore`, `README.md`, `docs/terminology.md`, `docs/incident_update_template.md`, `data/shipments.csv` and `fixtures/cases_bad_rows.csv` were updated to match.
- Updated tests: `conftest.py`, `test_ai_client.py`, `test_domain.py`, `test_failures.py`, `test_golden.py`, `test_loading.py`, `test_parsing.py`, `test_rerun.py`, `test_retry.py`, `test_rules.py`.
