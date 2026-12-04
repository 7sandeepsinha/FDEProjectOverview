"""Small file helpers used everywhere: read JSON, read CSV rows, and write a file safely.

Each helper does one job and is the only place that job is written down.
"""

import csv
import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import IO, Any


def read_json(path: Path) -> Any:
    """Parse a JSON file. A broken file raises json.JSONDecodeError, unchanged."""
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def read_csv_dicts(path: Path) -> list[dict[str, str | None]]:
    """Every data row as a dict keyed by the header. Short rows hold None for missing cells."""
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


@contextmanager
def atomic_write(path: Path, *, newline: str | None = None) -> Iterator[IO[str]]:
    """Open a temporary file beside `path`. Rename it over `path` only if the block succeeds.

    If the block raises, the temporary file is removed and the old `path` is left untouched.
    """
    path.parent.mkdir(parents=True, exist_ok=True) # make sure folder exists
    temp = path.with_name(path.name + ".tmp") # temp file with .tmp extension -> reports.json becomes reports.json.tmp
    try:
        with open(temp, "w", newline=newline, encoding="utf-8") as f:
            yield f
        os.replace(temp, path)  # reached only when the block ended without an error -> after successfully writing into the temp file, make this temp file as the new actual file
    finally:
        temp.unlink(missing_ok=True)  # after a successful rename there is nothing left to remove

# atomic - 0/1

# with timer("copy"):
#     with open("in.txt") as src:
#         with open("out.txt", "w") as dst:
#             dst.write(src.read())