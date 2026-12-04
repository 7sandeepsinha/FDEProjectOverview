"""Measure first. Time and memory are measured in separate runs, because tracemalloc slows code."""

import time
import tracemalloc
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Measurement:
    rows: int
    seconds: float | None
    peak_mb: float | None


def time_it(work: Callable[[], Any]) -> tuple[Any, float]:
    """Run `work` once and return its result and the seconds it took."""
    start = time.perf_counter()
    result = work()
    return result, time.perf_counter() - start


def peak_memory_mb(work: Callable[[], Any]) -> tuple[Any, float]:
    """Run `work` once and return its result and the peak Python memory it used, in MB.

    tracemalloc sees only memory that Python allocates. It slows the run a lot, so never read
    the seconds of a run that was measured this way.
    """
    tracemalloc.start()
    try:
        result = work()
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return result, peak / 1_000_000
