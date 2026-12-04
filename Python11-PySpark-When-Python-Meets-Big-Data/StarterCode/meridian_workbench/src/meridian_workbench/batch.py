"""Batch identity and output: a stable batch ID, a separate attempt ID, and files written safely."""

import csv
import hashlib
import json
import uuid
from collections.abc import Iterable, Sequence
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from meridian_workbench.domain import RejectedRecord
from meridian_workbench.fileio import atomic_write


def batch_id_from_parts(
    parts: Iterable[tuple[str, bytes]], batch_date: date, rules_text: str
) -> str:
    """The same sources, date and rules always give the same ID, on any machine.

    `parts` are (name, identity bytes) pairs, one per source. rules_text holds every setting that
    can change an answer, so a live run never reuses recorded answers, and a different duplicate
    policy never reuses an old result.
    """
    digest = hashlib.sha256()
    digest.update(batch_date.isoformat().encode("utf-8"))
    digest.update(rules_text.encode("utf-8"))
    for name, content in sorted(parts, key=lambda part: part[0]):  # sorted: listing order is moot
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(content)
        digest.update(b"\0")
    return "B-" + digest.hexdigest()[:12]


def batch_id_for(files: Sequence[Path], batch_date: date, rules_text: str) -> str:
    """The batch ID of a list of files. The same ID as batch_id_from_parts gives for their bytes."""
    parts = [(path.name, path.read_bytes()) for path in files]
    return batch_id_from_parts(parts, batch_date, rules_text)


def new_attempt_id() -> str:
    """Every run gets its own ID, so the attempt log can show each try separately."""
    return str(uuid.uuid4())


def write_json_atomic(path: Path, data: Any) -> None:
    """Write to a temporary name, then rename. A reader never sees a half-written file."""
    text = json.dumps(data, indent=2, sort_keys=True)  # built first: bad data fails before any file
    with atomic_write(path) as f:
        f.write(text)


def write_quarantine(rejected: Sequence[RejectedRecord], path: Path) -> None:
    with atomic_write(path, newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["source", "row_number", "category", "reason", "raw"])
        for record in sorted(rejected, key=lambda r: (r.source, r.row_number)):
            writer.writerow(
                [record.source, record.row_number, str(record.category), record.reason, record.raw]
            )


def log_attempt(out_dir: Path, attempt_id: str, outcome: str) -> None:
    stamp = datetime.now(UTC).isoformat(timespec="seconds")
    with open(out_dir / "attempts.log", "a", encoding="utf-8") as f:
        f.write(f"{stamp}  {attempt_id}  {outcome}\n")
