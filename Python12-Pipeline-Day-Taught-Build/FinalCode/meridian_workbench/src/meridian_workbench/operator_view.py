"""What the operator screen shows, as plain functions. No Streamlit in here, so tests are simple.

The screen reads files that a run already wrote. It never runs a batch and never calls a model.
"""

import hmac
import json
import os
from pathlib import Path
from typing import Any

from meridian_workbench.fileio import read_csv_dicts, read_json
from meridian_workbench.logs import read_events
from meridian_workbench.report import COUNT_ORDER


def has_batches(root: Path) -> bool:
    batches = root / "batches"
    return batches.is_dir() and any(batches.iterdir())


def pick_output_dir(project_root: Path) -> Path:
    """MERIDIAN_OUTPUT_DIR wins. Then real runs in outputs/. Then the committed sample."""
    chosen = os.environ.get("MERIDIAN_OUTPUT_DIR")
    if chosen:
        return Path(chosen)
    real = project_root / "outputs"
    return real if has_batches(real) else project_root / "sample_output"


def find_batches(root: Path) -> list[Path]:
    """Batch folders, newest first."""
    batches = root / "batches"
    if not batches.is_dir():
        return []
    folders = [p for p in batches.iterdir() if p.is_dir()]
    return sorted(folders, key=lambda p: p.stat().st_mtime, reverse=True)


def load_batch(folder: Path) -> dict[str, Any]:
    report_path = folder / "run_report.json"
    report = read_json(report_path) if report_path.is_file() else None
    quarantine: list[dict[str, str | None]] = []
    quarantine_path = folder / "quarantine.csv"
    if quarantine_path.is_file():
        quarantine = read_csv_dicts(quarantine_path)
    return {
        "batch_id": folder.name,
        "report": report,
        "quarantine": quarantine,
        "events": read_events(folder / "run.log.jsonl"),
    }


def load_evaluation(root: Path) -> dict[str, Any] | None:
    path = root / "evaluation_report.json"
    if not path.is_file():
        return None
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def ordered_counts(report: dict[str, Any]) -> list[tuple[str, int]]:
    """The JSON file sorts its keys, so the screen puts the counts back in reading order."""
    return [(name, report["counts"][name]) for name in COUNT_ORDER]


def headline(report: dict[str, Any]) -> str:
    return " · ".join(f"{n} {name}" for name, n in ordered_counts(report))


def halt_reason(events: list[dict[str, Any]]) -> str | None:
    """A batch with no report that logged a halt: say why, in the words the log used."""
    for event in reversed(events):
        if event["step"] == "halt":
            return str(event["detail"])
    return None


def hide_raw(rows: list[dict[str, str]], show_raw: bool) -> list[dict[str, str]]:
    """Raw rows can hold personal text, so they stay hidden unless the operator asks."""
    if show_raw:
        return rows
    return [{k: v for k, v in row.items() if k != "raw"} for row in rows]


def check_password(entered: str, expected: str) -> bool:
    return hmac.compare_digest(entered.encode("utf-8"), expected.encode("utf-8"))


# ---- Pipeline Day (Class 12): the finished run, read from the files it wrote ----


def find_pipeline_runs(root: Path) -> list[Path]:
    """Finished runs only: a current/ folder that has a manifest. Newest batch folder first."""
    base = root / "pipeline"
    if not base.is_dir():
        return []
    runs = [p / "current" for p in base.iterdir() if (p / "current" / "manifest.json").is_file()]
    return sorted(runs, key=lambda p: p.stat().st_mtime, reverse=True)


def _optional(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def load_pipeline_run(run: Path) -> dict[str, Any]:
    """Everything the screen shows. Missing AI files mean the AI step has not run yet."""
    return {
        "manifest": read_json(run / "manifest.json"),
        "quality": read_json(run / "quality_report.json"),
        "ai": _optional(run / "ai" / "ai_report.json"),
        "publish": _optional(run / "publish.json"),
        "rows": (_optional(run / "ai" / "operator_rows.json") or {"rows": []})["rows"],
    }


def suggestions_visible(run: dict[str, Any]) -> bool:
    """Suggestions are shown only when the publish gate said so. Facts are always shown."""
    return bool(run["publish"] and run["publish"]["suggestions_published"])


def pipeline_headline(run: dict[str, Any]) -> list[str]:
    q, m, ai, pub = run["quality"], run["manifest"], run["ai"], run["publish"]
    cases, quarantine = m["tables"]["curated/cases"]["rows"], m["tables"]["quarantine"]["rows"]
    checks = q["checks"]
    warned = sum(c["status"] == "WARN" for c in checks)
    lines = [
        f"Batch {q['batch_id']} · attempt {q['attempt_id']} · as of {q['as_of']} · {q['outcome']}",
        f"Facts: {cases} curated cases · {quarantine} quarantined rows · "
        f"{q['funnel']['written']} review candidates (cap {q['funnel']['cap']})",
        f"Quality gate: {len(checks)} checks · {warned} warnings",
    ]
    if ai is None:
        return [*lines, "AI step: not run yet"]
    statuses = " · ".join(f"{n} {name}" for name, n in ai["by_status"].items())
    simulated = " (SIMULATED model)" if ai["simulated"] else ""
    lines += [
        f"Suggestions{simulated}: {statuses}",
        f"Calls made {ai['calls_made']} of cap {ai['cap']} · reused {ai['reused_from_cache']}",
        f"Latency p50 {ai['latency_ms_p50']} ms · p95 {ai['latency_ms_p95']} ms · "
        f"tokens {ai['input_tokens']} in, {ai['output_tokens']} out · ${ai['cost_usd']:.4f}",
        f"Review: {ai['human_review']} of {ai['candidates']} need a person "
        f"({ai['review_share']:.0%})",
    ]
    if pub is None:
        return [*lines, "Publish: not decided yet"]
    word = "suggestions published" if pub["suggestions_published"] else "suggestions withheld"
    return [*lines, f"Publish: {pub['status']} · facts published · {word}"]


def shown_rows(run: dict[str, Any]) -> list[dict[str, Any]]:
    """The candidate rows for the screen. A held run shows the facts and hides the suggestions."""
    if suggestions_visible(run):
        return list(run["rows"])
    hidden = ("status", "issue_family", "evidence_span", "review", "review_reason")
    return [{k: v for k, v in row.items() if k not in hidden} for row in run["rows"]]
