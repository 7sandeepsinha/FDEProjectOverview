"""What one pipeline run is allowed to read, what it must prove, and where it writes.

Everything the job needs is declared here, once, before Spark starts: the input files and which
of them are required, what one row of each means (the grain), the identifiers, the batch and
attempt ids, the output folder and the quality thresholds. The stages in job.py read this object
and nothing else, so a run can be described in one place and a test can build its own.
"""

import hashlib
import json
import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from meridian_workbench.config import PROJECT_ROOT
from meridian_workbench.legacy import LEGACY_STATUS_MAP

HISTORY_NAME = "cases_2024.parquet"
PIPELINE_FILE = PROJECT_ROOT / "config" / "pipeline.toml"
# The order that picks which candidates fit under the cap. Written in words so that the run's
# fingerprint changes when somebody changes the order in code (see rules_version).
CANDIDATE_ORDER = "days_overdue desc, case_id asc"


@dataclass(frozen=True)
class Source:
    """One input: its file, its format, whether the run may go on without it, what a row is."""

    name: str
    file: str
    kind: str  # csv, json or parquet
    required: bool
    grain: str
    keys: tuple[str, ...]


SOURCES = (
    Source("cases", "cases.csv", "csv", True, "one row per case_id", ("case_id",)),
    Source("notes", "notes.json", "json", True, "one row per note_id", ("note_id",)),
    Source("shipments", "shipments.csv", "csv", True, "one row per order_id", ("order_id",)),
    Source("history", HISTORY_NAME, "parquet", False, "one row per case_id", ("case_id",)),
)
CASE_GRAIN = "one row per case_id, across every source"
IDENTIFIERS = ("case_id", "order_id")


@dataclass(frozen=True)
class Thresholds:
    max_quarantine_share: float
    max_join_amplification: float
    min_shipment_coverage: float
    max_stale_share: float
    hold_shipment_states: tuple[str, ...]
    max_scan_age_days: int


@dataclass(frozen=True)
class PipelineConfig:
    data_dir: Path
    history: Path | None
    out_root: Path
    as_of: date
    batch_id: str
    attempt_id: str
    thresholds: Thresholds
    min_note_words: int
    max_candidates: int
    required_files: tuple[str, ...]

    @property
    def batch_dir(self) -> Path:
        return self.out_root / self.batch_id

    @property
    def current(self) -> Path:
        return self.batch_dir / "current"

    def path_of(self, source: Source) -> Path:
        if source.name == "history":
            assert self.history is not None
            return self.history
        return self.data_dir / source.file

    def declared(self) -> list[Source]:
        """The sources this run will use: every file source, and history only when it is given."""
        return [s for s in SOURCES if s.name != "history" or self.history is not None]


def file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def batch_id_for(as_of: date, files: list[tuple[str, Path]]) -> str:
    """The batch is its inputs. The same files and the same date always give the same id."""
    parts = [as_of.isoformat()]
    for name, path in files:
        parts.append(f"{name}:{file_sha(path) if path.is_file() else 'missing'}")
    return "B-" + hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:12]


def next_attempt_id(batch_dir: Path) -> str:
    """A-001, A-002, ... counted from the attempts file. A crashed attempt still counts."""
    log = batch_dir / "attempts.jsonl"
    started = 0
    if log.is_file():
        for line in log.read_text(encoding="utf-8").splitlines():
            started += json.loads(line)["event"] == "started"
    return f"A-{started + 1:03d}"


def record_attempt(batch_dir: Path, attempt_id: str, event: str, outcome: str = "") -> None:
    batch_dir.mkdir(parents=True, exist_ok=True)
    line = json.dumps({"attempt_id": attempt_id, "event": event, "outcome": outcome})
    with open(batch_dir / "attempts.jsonl", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def rules_version(config: PipelineConfig) -> str:
    """A short fingerprint of every rule that can change an output without the inputs changing.

    Same batch and same rules_version must give the same content hashes. A new rules_version is the
    explanation when they do not.
    """
    t = config.thresholds
    text = json.dumps(
        {
            "legacy_status_map": LEGACY_STATUS_MAP,
            "candidate_order": CANDIDATE_ORDER,
            "hold": list(t.hold_shipment_states),
            "max_scan_age_days": t.max_scan_age_days,
            "min_note_words": config.min_note_words,
            "max_candidates": config.max_candidates,
        },
        sort_keys=True,
    )
    return "R-" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


def load_config(
    *,
    as_of: date,
    data_dir: Path | None = None,
    history: Path | None | str = "default",
    out_root: Path | None = None,
    max_quarantine_share: float | None = None,
    max_candidates: int | None = None,
) -> PipelineConfig:
    with open(PIPELINE_FILE, "rb") as f:
        raw = tomllib.load(f)
    data = data_dir or PROJECT_ROOT / raw["inputs"]["data_dir"]
    hist: Path | None
    if history == "default":
        hist = PROJECT_ROOT / raw["inputs"]["history"]
    else:
        hist = history if isinstance(history, Path) else None
    q = raw["quality"]
    thresholds = Thresholds(
        max_quarantine_share=(
            q["max_quarantine_share"] if max_quarantine_share is None else max_quarantine_share
        ),
        max_join_amplification=q["max_join_amplification"],
        min_shipment_coverage=q["min_shipment_coverage"],
        max_stale_share=q["max_stale_share"],
        hold_shipment_states=tuple(q["hold_shipment_states"]),
        max_scan_age_days=q["max_scan_age_days"],
    )
    out = out_root or PROJECT_ROOT / raw["outputs"]["root"]
    files = [("cases", data / "cases.csv"), ("notes", data / "notes.json")]
    files.append(("shipments", data / "shipments.csv"))
    if hist is not None:
        files.append(("history", hist))
    batch_id = batch_id_for(as_of, files)
    return PipelineConfig(
        data_dir=data,
        history=hist,
        out_root=out,
        as_of=as_of,
        batch_id=batch_id,
        attempt_id=next_attempt_id(out / batch_id),
        thresholds=thresholds,
        min_note_words=raw["candidates"]["min_note_words"],
        max_candidates=max_candidates or raw["candidates"]["max_candidates"],
        required_files=tuple(raw["inputs"]["required"]),
    )
