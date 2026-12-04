"""Structured run logs: one JSON object per line, with a fixed set of fields.

The logger has no place to put note text or a key. A free-text detail is cleaned first: key-like
strings are masked and the text is cut short. Count, time and token numbers are always safe.
"""

import json
import re
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SECRET_LIKE = re.compile(
    r"(sk-[A-Za-z0-9_\-]{6,}|bearer\s+\S+|api[_-]?key\s*[=:]\s*\S+)", re.IGNORECASE
)
MAX_DETAIL = 200


def redact(text: str) -> str:
    """Mask anything that looks like a key, then cut the text to a safe length."""
    return SECRET_LIKE.sub("[REDACTED]", text)[:MAX_DETAIL]


class RunLogger:
    """Writes one event per call: to a file by default, or to `emit` when one is given."""

    def __init__(
        self,
        path: Path,
        batch_id: str,
        attempt_id: str,
        *,
        emit: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self.path = path
        self.batch_id = batch_id
        self.attempt_id = attempt_id
        self._emit = emit or self._append_to_file

    def log(
        self,
        step: str,
        *,
        source: str | None = None,
        status: str | None = None,
        counts: dict[str, int] | None = None,
        latency_ms: int | None = None,
        usage: dict[str, int] | None = None,
        detail: str | None = None,
    ) -> None:
        event: dict[str, Any] = {
            "ts": datetime.now(UTC).isoformat(timespec="seconds"),
            "batch_id": self.batch_id,
            "attempt_id": self.attempt_id,
            "step": step,
            "source": source,
            "status": status,
            "counts": counts,
            "latency_ms": latency_ms,
            "usage": usage,
            "detail": redact(detail) if detail else None,
        }
        self._emit(event)

    def _append_to_file(self, event: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as f:  # append-only, like attempts.log
            f.write(json.dumps(event, sort_keys=True) + "\n")


@contextmanager
def timed() -> Iterator[dict[str, int]]:
    """Yield a dict that holds latency_ms once the block ends."""
    box: dict[str, int] = {}
    start = time.perf_counter()
    try:
        yield box
    finally:
        box["latency_ms"] = round((time.perf_counter() - start) * 1000)


def read_events(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]
