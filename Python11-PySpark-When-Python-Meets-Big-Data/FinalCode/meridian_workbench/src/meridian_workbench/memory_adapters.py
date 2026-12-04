"""Adapters that keep everything in memory: for tests, dry runs and demos. No file is touched.

A MemoryRecordSource holds the raw records it is given. A MemoryStore keeps what a batch writes.
Both keep the same promises as the file adapters (ports.py), so the application cannot tell
them apart. tests/test_ports.py proves that with the same run on both.
"""

import json
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path
from typing import Any

from meridian_workbench.domain import RejectedRecord
from meridian_workbench.errors import MissingSource
from meridian_workbench.logs import RunLogger
from meridian_workbench.ports import RecordSource, SourceSet


class MemoryRecordSource:
    def __init__(
        self,
        name: str,
        items: Sequence[Any],
        *,
        first_position: int = 1,
        identity: bytes | None = None,
    ) -> None:
        self.name = name
        self._items = list(items)
        self._first = first_position  # 2 mimics a CSV file: line 1 is the header
        self._identity = identity

    def exists(self) -> bool:
        return True

    def records(self) -> Iterator[tuple[int, Any]]:
        return enumerate(self._items, start=self._first)

    def identity(self) -> bytes:
        if self._identity is not None:
            return self._identity
        return json.dumps(self._items, sort_keys=True, default=str).encode("utf-8")


class MissingMemorySource:
    """A source that is not there, for a test of the missing-file halt."""

    def __init__(self, name: str) -> None:
        self.name = name

    def exists(self) -> bool:
        return False

    def records(self) -> Iterator[tuple[int, Any]]:
        raise MissingSource(f"{self.name} is missing")

    def identity(self) -> bytes:
        raise MissingSource(f"{self.name} is missing")


def copy_to_memory(source: RecordSource, *, first_position: int) -> MemoryRecordSource:
    """Read a real source once, and hold what it gave, with the same identity bytes."""
    items = [item for _, item in source.records()]
    return MemoryRecordSource(
        source.name, items, first_position=first_position, identity=source.identity()
    )


def memory_sources(
    sources: SourceSet,
) -> SourceSet:
    """A copy of any SourceSet that lives in memory. Same records, same identity, no files."""
    return SourceSet(
        cases=copy_to_memory(sources.cases, first_position=2),
        notes=copy_to_memory(sources.notes, first_position=1),
        shipments=copy_to_memory(sources.shipments, first_position=2),
        inventory=copy_to_memory(sources.inventory, first_position=2),
        where="memory",
    )


class MemoryStore:
    """What one batch wrote, kept in plain attributes so a test can look at it."""

    def __init__(self) -> None:
        self.quarantine: list[RejectedRecord] = []
        self.results: list[dict[str, Any]] = []
        self.documents: dict[str, Any] = {}
        self.attempts: list[tuple[str, str]] = []
        self.events: list[dict[str, Any]] = []

    def write_quarantine(self, rejected: Sequence[RejectedRecord]) -> None:
        self.quarantine = list(rejected)

    def write_results(self, results: Iterable[dict[str, Any]]) -> int:
        collected = list(results)  # a failure above raises here, and nothing is kept
        self.results = collected
        return len(collected)

    def write_document(self, name: str, data: Any) -> None:
        self.documents[name] = json.loads(json.dumps(data, sort_keys=True))

    def read_document(self, name: str) -> Any | None:
        return self.documents.get(name)

    def log_attempt(self, attempt_id: str, outcome: str) -> None:
        self.attempts.append((attempt_id, outcome))

    def open_logger(self, batch_id: str, attempt_id: str) -> RunLogger:
        return RunLogger(Path("memory"), batch_id, attempt_id, emit=self.events.append)
