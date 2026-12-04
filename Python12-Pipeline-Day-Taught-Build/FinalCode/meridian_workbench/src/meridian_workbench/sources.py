"""Pull independent sources at the same time, and keep every outcome under its source name.

Pulling a source is waiting: the program asks, then does nothing until the answer arrives. Three
pulls that do not need each other can wait together. What we must not lose while doing that is
WHICH answer belongs to WHICH source, and WHICH pulls failed.
"""

import time
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor, as_completed
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from meridian_workbench.file_adapters import folder_sources
from meridian_workbench.judge import load_inventory, load_notes, load_shipments
from meridian_workbench.logs import RunLogger
from meridian_workbench.ports import SourceSet


@dataclass(frozen=True)
class PullOutcome:
    """What one pull gave back: a value or an error, never both, always with its name."""

    name: str
    value: Any = None
    error: Exception | None = None
    seconds: float = 0.0

    @property
    def ok(self) -> bool:
        return self.error is None

    def get(self) -> Any:
        """The value, or the original error with its traceback."""
        if self.error is not None:
            raise self.error
        return self.value


def _timed(name: str, pull: Callable[[], Any]) -> PullOutcome:
    """Run one pull. An ordinary failure becomes an outcome; it never escapes into the pool."""
    start = time.perf_counter()
    try:
        value = pull()
    except Exception as error:  # a failed pull is data here, so the other pulls can finish
        return PullOutcome(name, error=error, seconds=time.perf_counter() - start)
    return PullOutcome(name, value=value, seconds=time.perf_counter() - start)


def pull_sequential(pulls: Mapping[str, Callable[[], Any]]) -> dict[str, PullOutcome]:
    """One after another. A failure is recorded and the next pull still runs."""
    return {name: _timed(name, pull) for name, pull in pulls.items()}


def pull_threaded(
    pulls: Mapping[str, Callable[[], Any]], *, max_workers: int, timeout: float | None = None
) -> dict[str, PullOutcome]:
    """All pulls at once, on threads. The result has the caller's names in the caller's order.

    `timeout` is the total time we are willing to wait. A pull that has not finished by then is
    reported as a TimeoutError outcome. A thread cannot be stopped from outside, so that pull may
    still be running; we stop waiting for it, we do not stop it.
    """
    started = time.perf_counter()
    pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="pull")
    futures = {pool.submit(_timed, name, pull): name for name, pull in pulls.items()}
    finished: dict[str, PullOutcome] = {}
    try:
        for future in as_completed(futures, timeout=timeout):
            finished[futures[future]] = future.result()
    except FutureTimeout:
        pass  # whatever is not in `finished` is reported below
    finally:
        pool.shutdown(wait=False, cancel_futures=True)  # do not wait for a pull that timed out
    waited = time.perf_counter() - started
    return {
        name: finished.get(
            name,
            PullOutcome(
                name, error=TimeoutError(f"{name}: no answer in {timeout}s"), seconds=waited
            ),
        )
        for name in pulls
    }


def pull(
    pulls: Mapping[str, Callable[[], Any]], *, workers: int, timeout: float | None = None
) -> dict[str, PullOutcome]:
    """One worker means one after another, exactly as before. More means threads."""
    if workers <= 1:
        return pull_sequential(pulls)
    return pull_threaded(pulls, max_workers=workers, timeout=timeout)


LOOKUPS = ("notes", "shipments", "inventory")


def _after(seconds: float, pull_one: Callable[[], Any]) -> Callable[[], Any]:
    """Wait first, then pull. Only the demos and bench.py use it, to SIMULATE a slow source."""

    def run() -> Any:
        time.sleep(seconds)
        return pull_one()

    return run


def pull_sources(
    sources: SourceSet,
    *,
    workers: int,
    timeout: float | None = None,
    delays: Mapping[str, float] | None = None,
    logger: RunLogger | None = None,
) -> dict[str, Any]:
    """Read notes, shipments and inventory from any sources, at the same time when workers > 1.

    Every pull is logged, failed or not. If any pull failed, the first failure in the fixed order
    notes, shipments, inventory is raised, so the same input always stops with the same error.
    Each value is the (data, ledger) pair that the matching judge function returns.
    """
    pulls: dict[str, Callable[[], Any]] = {
        "notes": lambda: load_notes(sources.notes),
        "shipments": lambda: load_shipments(sources.shipments),
        "inventory": lambda: load_inventory(sources.inventory),
    }
    if delays:
        pulls = {name: _after(delays.get(name, 0.0), fn) for name, fn in pulls.items()}
    outcomes = pull(pulls, workers=workers, timeout=timeout)
    for name in LOOKUPS:
        outcome = outcomes[name]
        if logger:
            status = "OK" if outcome.ok else type(outcome.error).__name__
            logger.log("pull", source=name, status=status, latency_ms=round(outcome.seconds * 1000))
    for name in LOOKUPS:
        outcomes[name].get()  # raises the original error of the first pull that failed
    return {name: outcomes[name].value for name in LOOKUPS}


def pull_lookups(
    data_dir: Path,
    *,
    workers: int,
    timeout: float | None = None,
    delays: Mapping[str, float] | None = None,
    logger: RunLogger | None = None,
) -> dict[str, Any]:
    """The same, for a data folder. Kept for older callers; pull_sources is the general one."""
    return pull_sources(
        folder_sources(data_dir), workers=workers, timeout=timeout, delays=delays, logger=logger
    )
