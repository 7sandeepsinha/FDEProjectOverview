"""What the operator screen shows, as plain functions. No Streamlit in here, so tests are simple.

The screen reads files that a run already wrote. It never runs a batch and never calls a model.
"""

import csv
import hmac
import json
import os
from pathlib import Path
from typing import Any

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
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.is_file() else None
    quarantine: list[dict[str, str]] = []
    quarantine_path = folder / "quarantine.csv"
    if quarantine_path.is_file():
        with open(quarantine_path, newline="", encoding="utf-8") as f:
            quarantine = list(csv.DictReader(f))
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
