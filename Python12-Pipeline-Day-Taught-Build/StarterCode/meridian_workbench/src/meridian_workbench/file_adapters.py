"""Adapters for files and folders: the only place that opens a source file or writes a batch folder.

They keep the promises in ports.py. Reading uses the small helpers in fileio.py and batch.py, so
the bytes written are the same as before Class 10.
"""

import json
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path
from typing import Any

from meridian_workbench.batch import log_attempt, write_json_atomic, write_quarantine
from meridian_workbench.domain import RejectedRecord
from meridian_workbench.errors import UnreadableSource
from meridian_workbench.fileio import iter_csv_dicts, read_json, write_json_array
from meridian_workbench.logs import RunLogger
from meridian_workbench.ports import SourceSet

SOURCE_NAMES = ("cases.csv", "notes.json", "shipments.csv", "inventory.csv")


class CsvFileSource:
    """A CSV file. The position of a record is its line number: line 1 is the header."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.name = path.name

    def exists(self) -> bool:
        return self.path.is_file()

    def records(self) -> Iterator[tuple[int, Any]]:
        return enumerate(iter_csv_dicts(self.path), start=2)

    def identity(self) -> bytes:
        return self.path.read_bytes()


class JsonListFileSource:
    """A JSON file that holds a list. The position of a record is its place in the list."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.name = path.name

    def exists(self) -> bool:
        return self.path.is_file()

    def records(self) -> Iterator[tuple[int, Any]]:
        try:
            items = read_json(self.path)
        except json.JSONDecodeError as error:
            raise UnreadableSource(f"{self.name} is not valid JSON: {error}") from error
        if not isinstance(items, list):
            raise UnreadableSource(f"{self.name} must hold a list of notes")
        return enumerate(items, start=1)

    def identity(self) -> bytes:
        return self.path.read_bytes()


def folder_sources(data_dir: Path) -> SourceSet:
    """The four files of one data folder, as a SourceSet."""
    return SourceSet(
        cases=CsvFileSource(data_dir / "cases.csv"),
        notes=JsonListFileSource(data_dir / "notes.json"),
        shipments=CsvFileSource(data_dir / "shipments.csv"),
        inventory=CsvFileSource(data_dir / "inventory.csv"),
        where=str(data_dir),
    )


class FolderStore:
    """One batch folder: outputs/batches/<batch id>/. Writes safely, and keeps the run history."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def write_quarantine(self, rejected: Sequence[RejectedRecord]) -> None:
        write_quarantine(rejected, self.root / "quarantine.csv")

    def write_results(self, results: Iterable[dict[str, Any]]) -> int:
        return write_json_array(self.root / "attention_report.json", results)

    def write_document(self, name: str, data: Any) -> None:
        write_json_atomic(self.root / name, data)

    def read_document(self, name: str) -> Any | None:
        path = self.root / name
        if not path.is_file():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def log_attempt(self, attempt_id: str, outcome: str) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        log_attempt(self.root, attempt_id, outcome)

    def open_logger(self, batch_id: str, attempt_id: str) -> RunLogger:
        return RunLogger(self.root / "run.log.jsonl", batch_id, attempt_id)
