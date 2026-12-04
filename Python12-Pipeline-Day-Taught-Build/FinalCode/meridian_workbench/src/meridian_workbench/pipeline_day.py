"""One command for the whole day: python -m meridian_workbench.pipeline_day

  1. the Spark job reads, validates, transforms, joins, checks quality and writes
  2. Spark is stopped. Only now does the Python side start
  3. the AI step asks the model about cleared candidates, under a cap, with a cache
  4. the held-out evaluation and the publish gate decide whether suggestions go out
  5. the operator summary prints what the operator screen will show

A halted Spark job stops everything after it: no model call is made on a batch that failed quality.
"""

import argparse
from datetime import date
from pathlib import Path

from meridian_workbench.batch_model import make_caller
from meridian_workbench.config import load_settings
from meridian_workbench.enrich import enrich_run, settings_for_ai
from meridian_workbench.errors import QualityGateFailed
from meridian_workbench.operator_view import load_pipeline_run, pipeline_headline
from meridian_workbench.publish import publish_run
from meridian_workbench.spark.job import CasePipelineJob
from meridian_workbench.spark.job_config import load_config
from meridian_workbench.spark.session import build_session


def main() -> int:
    settings = load_settings()
    parser = argparse.ArgumentParser(description="Run the pipeline, the AI step and the gate.")
    parser.add_argument("--data", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--as-of", type=date.fromisoformat, default=settings.batch_date)
    parser.add_argument("--max-calls", type=int, default=None)
    parser.add_argument("--max-quarantine-share", type=float, default=None)
    parser.add_argument("--drift", action="store_true", help="simulate a model that changed")
    args = parser.parse_args()

    config = load_config(
        as_of=args.as_of, data_dir=args.data, out_root=args.out,
        max_quarantine_share=args.max_quarantine_share,
    )  # fmt: skip
    spark = build_session("meridian-pipeline-day")
    try:
        result = CasePipelineJob(spark, config).run()
    except QualityGateFailed as halt:
        print(f"HALTED: {halt}\nno model call was made")
        return 2
    finally:
        spark.stop()  # the AI step below runs with no Spark session alive
    if result.outcome == "HALTED":
        bad = [c for c in result.report["checks"] if c["status"] == "FAIL"]
        print("HALTED: " + "; ".join(f"{c['name']}: {c['observed']}" for c in bad))
        print(f"evidence is in {result.folder}; no model call was made")
        return 2
    print(f"spark job: {result.outcome}, batch {config.batch_id}, attempt {config.attempt_id}")

    ai_settings = settings_for_ai(settings, args.max_calls)
    enrich_run(result.folder, ai_settings, make_caller(drift=args.drift), simulated=True)
    publish_run(result.folder, ai_settings, make_caller(drift=args.drift, faults=False))
    print()
    for line in pipeline_headline(load_pipeline_run(result.folder)):
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
