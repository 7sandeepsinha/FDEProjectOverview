"""Small file helpers used everywhere: read JSON, read CSV rows, and write a file safely.

Each helper does one job and is the only place that job is written down.
"""

import csv
import json
import os
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import IO, Any


def read_json(path: Path) -> Any:
    """Parse a JSON file. A broken file raises json.JSONDecodeError, unchanged."""
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def iter_csv_dicts(path: Path) -> Iterator[dict[str, str | None]]:
    """One data row at a time, as a dict keyed by the header. The file stays open while you loop.

    Short rows hold None for missing cells. Only the row you are on is in memory.
    """
    with open(path, newline="", encoding="utf-8") as f:
        yield from csv.DictReader(f)


def read_csv_dicts(path: Path) -> list[dict[str, str | None]]:
    """Every data row at once. Fine for small files; for a big export, use iter_csv_dicts."""
    return list(iter_csv_dicts(path))


@contextmanager
def atomic_write(path: Path, *, newline: str | None = None) -> Iterator[IO[str]]:
    """Open a temporary file beside `path`. Rename it over `path` only if the block succeeds.

    If the block raises, the temporary file is removed and the old `path` is left untouched.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    try:
        with open(temp, "w", newline=newline, encoding="utf-8") as f:
            yield f
        os.replace(temp, path)  # reached only when the block ended without an error
    finally:
        temp.unlink(missing_ok=True)  # after a successful rename there is nothing left to remove


def write_json_array(path: Path, items: Iterable[Any]) -> int:
    """Write items as one JSON array, one item at a time, and return how many were written.

    The bytes are the same as json.dumps(list(items), indent=2, sort_keys=True), so a report
    written this way is the same file as before. If the iterable raises half way, the
    temporary file is removed and the old `path` is left untouched.
    """
    count = 0
    with atomic_write(path) as f:
        for item in items:
            text = json.dumps(item, indent=2, sort_keys=True).replace("\n", "\n  ")
            f.write(("[\n  " if count == 0 else ",\n  ") + text)
            count += 1
        f.write("\n]" if count else "[]")
    return count
