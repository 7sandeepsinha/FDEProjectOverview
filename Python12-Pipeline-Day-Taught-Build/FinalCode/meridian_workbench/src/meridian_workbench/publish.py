"""The publish gate: python -m meridian_workbench.publish --run <batch>/current

Nothing reaches the operator as a published result until three things hold: the Spark job finished
and passed its quality gate, the held-out semantic evaluation clears every threshold in
config/quality.toml, and the run itself is within its review and cost limits. If any one fails the
run is HELD: the facts are still published (curated cases, quarantine, quality report), and the
suggestions are withheld. That is the fallback. It needs no model and no new code.

The held-out set (golden/heldout_set.json) holds notes that no prompt, rule or threshold was tuned
on. Each evaluation starts with an empty cache, so a changed model cannot hide behind old answers.
"""

import argparse
import json
import tempfile
import tomllib
from dataclasses import replace
from pathlib import Path
from typing import Any

from meridian_workbench.config import PROJECT_ROOT, Settings, load_settings
from meridian_workbench.enrich import settings_for_ai
from meridian_workbench.evaluation import eval_set_version, evaluate
from meridian_workbench.gateway import Caller
from meridian_workbench.golden import load_golden
from meridian_workbench.run_files import write_json

QUALITY_FILE = PROJECT_ROOT / "config" / "quality.toml"
HELDOUT = PROJECT_ROOT / "golden" / "heldout_set.json"
AI_MEASURES = [
    ("structural_validity", "min_structural_validity"),
    ("grounded", "min_grounded"),
    ("category_correct", "min_category_correct"),
    ("abstention_correct", "min_abstention_correct"),
]


def load_gates() -> dict[str, Any]:
    with open(QUALITY_FILE, "rb") as f:
        gates: dict[str, Any] = tomllib.load(f)
    return gates


def heldout_evaluation(settings: Settings, caller: Caller, path: Path = HELDOUT) -> dict[str, Any]:
    """The held-out evaluation, with a private empty cache: no old answer can stand in."""
    with tempfile.TemporaryDirectory() as scratch:
        isolated = replace(settings, output_dir=Path(scratch))
        return evaluate(load_golden(path), isolated, eval_set_version(path), caller)


def decide(
    quality_report: dict[str, Any],
    ai_report: dict[str, Any],
    heldout: dict[str, Any],
    gates: dict[str, Any],
) -> tuple[str, list[str], list[dict[str, Any]]]:
    """PUBLISHED or HELD, the reasons, and every gate line with its result."""
    lines: list[dict[str, Any]] = []

    def gate(name: str, observed: float, limit: float, higher_is_better: bool) -> None:
        ok = observed >= limit if higher_is_better else observed <= limit
        lines.append({"gate": name, "observed": observed, "limit": limit, "ok": ok})

    gate("spark quality gate", 0.0 if quality_report["outcome"] == "HALTED" else 1.0, 1.0, True)
    for measure, key in AI_MEASURES:
        share = heldout[measure]["share"]
        gate(f"held-out {measure}", 0.0 if share is None else share, gates["ai_gate"][key], True)
    gate("review share", ai_report["review_share"], gates["run_gate"]["max_review_share"], False)
    gate("run cost usd", ai_report["cost_usd"], gates["run_gate"]["max_run_cost_usd"], False)
    reasons = [f"{x['gate']}: {x['observed']} against {x['limit']}" for x in lines if not x["ok"]]
    return ("HELD" if reasons else "PUBLISHED"), reasons, lines


def publish_run(run: Path, settings: Settings, caller: Caller) -> dict[str, Any]:
    quality = json.loads((run / "quality_report.json").read_text(encoding="utf-8"))
    ai_report = json.loads((run / "ai" / "ai_report.json").read_text(encoding="utf-8"))
    heldout = heldout_evaluation(settings, caller)
    write_json(run / "ai" / "heldout_evaluation.json", heldout)
    status, reasons, lines = decide(quality, ai_report, heldout, load_gates())
    decision = {
        "status": status,
        "batch_id": quality["batch_id"],
        "attempt_id": quality["attempt_id"],
        "facts_published": True,
        "suggestions_published": status == "PUBLISHED",
        "reasons": reasons,
        "gates": lines,
        "heldout_set": heldout["eval_set_version"],
        "heldout_cases": heldout["cases_evaluated"],
        "model": settings.model,
        "prompt_version": settings.prompt_version,
    }
    write_json(run / "publish.json", decision)
    return decision


def main() -> int:
    from meridian_workbench.batch_model import make_caller

    parser = argparse.ArgumentParser(
        description="Evaluate on the held-out set, then publish or hold."
    )
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--drift", action="store_true", help="simulate a model that changed")
    args = parser.parse_args()
    settings = settings_for_ai(load_settings(), None)
    decision = publish_run(args.run, settings, make_caller(drift=args.drift, faults=False))
    print(
        f"held-out set {decision['heldout_set']}, {decision['heldout_cases']} cases "
        "(SIMULATED model)"
    )
    for g in decision["gates"]:
        print(f"{'PASS' if g['ok'] else 'FAIL'} {g['gate']}: {g['observed']} (limit {g['limit']})")
    print(f"{decision['status']}: facts published, suggestions "
          f"{'published' if decision['suggestions_published'] else 'withheld'}")  # fmt: skip
    for reason in decision["reasons"]:
        print(f"  because {reason}")
    return 0 if decision["status"] == "PUBLISHED" else 3


if __name__ == "__main__":
    raise SystemExit(main())
