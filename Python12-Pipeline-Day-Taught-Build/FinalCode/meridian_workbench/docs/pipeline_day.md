# Pipeline Day runbook (Class 12)

One command runs a batch from files to an operator-ready result:

    python -m meridian_workbench.pipeline_day

Stages, in order: Spark job (read, validate, transform, join, quality_check, write), then Spark stops, then enrich (the capped model step), publish (the gate), operator summary.

## What a run leaves behind

    outputs/pipeline/<batch id>/
      attempts.jsonl            every attempt, started and finished
      suggestion_cache.json     answers already paid for
      current/                  the last finished run (swapped in whole)
        manifest.json           written last; rows and content hash per table
        quality_report.json     14 checks, funnel, outcome
        curated/ quarantine/ review_candidates/
        ai/                     suggestions, review_queue.csv, ai_report.json, heldout_evaluation.json
        publish.json            PUBLISHED or HELD, and why
      halted/                   only when a block check failed: quarantine + quality_report, no manifest

## Operating steps

1. Run the command. Exit 0 and `PUBLISHED`: open the operator page and review `ai/review_queue.csv`.
2. Exit 2 (`HALTED`): the evidence is in `halted/`. No model call was made. Fix the source or ask its owner; do not raise a threshold to get a pass.
3. Exit 3 (`HELD`): facts are published, suggestions are withheld. Read `publish.json` for the failing gate line.
4. A rerun of the same batch is safe: same batch id, new attempt id, same hashes, cached suggestions reused.
5. If hashes change with the same batch id, compare `rules_version` in the two manifests. A new one explains the change.

## Fallback and rollback

Facts-only is the fallback: publish the curated cases and the quarantine table and show no suggestions. To roll back, point readers at the previous batch folder; `current/` is replaced whole, so there are no half-written runs.

## Simulated parts

The model is a stand-in (`batch_model.py`): no network, no key, no cost. Latency and tokens are stand-ins. Prices are the dated teaching table in `config/prices.toml`.
