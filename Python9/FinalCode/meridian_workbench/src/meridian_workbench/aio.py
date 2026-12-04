"""Small asyncio tools: a bounded, keyed runner and a gate that spaces out the starts of calls.

Everything in the event loop runs on one thread, and a task only gives up control at an `await`.
Code between two awaits cannot be interrupted by another task, so the few lines that read and
change shared state below need no lock.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable, Hashable, Mapping
from dataclasses import dataclass
from typing import Generic, TypeVar

K = TypeVar("K", bound=Hashable)
T = TypeVar("T")

OK, FAILED, TIMEOUT, CANCELLED = "OK", "FAILED", "TIMEOUT", "CANCELLED"


@dataclass(frozen=True)
class JobOutcome(Generic[K, T]):
    """What one job gave back, under the key it was given. Never missing, never anonymous."""

    key: K
    status: str  # OK, FAILED, TIMEOUT or CANCELLED
    value: T | None = None
    error: BaseException | None = None
    seconds: float = 0.0


async def run_bounded(
    jobs: Mapping[K, Callable[[], Awaitable[T]]],
    *,
    limit: int,
    job_timeout: float | None = None,
    overall_timeout: float | None = None,
) -> dict[K, JobOutcome[K, T]]:
    """Run every job, at most `limit` at a time, and return one outcome for every key.

    - A job that raises is a FAILED outcome. It does not stop the others.
    - A job that takes longer than `job_timeout` is a TIMEOUT outcome.
    - When `overall_timeout` passes, jobs still running are cancelled and reported as CANCELLED.
      Outcomes that were already finished are kept: that is a partial result, not a lost run.
    The result has the same keys, in the same order, as `jobs`.
    """
    if limit < 1:
        raise ValueError("limit must be at least 1")
    if not jobs:
        return {}  # asyncio.wait refuses an empty set: nothing to run is a normal case
    gate = asyncio.Semaphore(limit)

    async def one(key: K, make: Callable[[], Awaitable[T]]) -> JobOutcome[K, T]:
        async with gate:  # waiting for a place is not counted in the job's own time
            start = time.perf_counter()
            try:
                async with asyncio.timeout(job_timeout):
                    value = await make()
            except TimeoutError as error:
                return JobOutcome(key, TIMEOUT, error=error, seconds=time.perf_counter() - start)
            except Exception as error:  # CancelledError is not an Exception: it passes through
                return JobOutcome(key, FAILED, error=error, seconds=time.perf_counter() - start)
            return JobOutcome(key, OK, value=value, seconds=time.perf_counter() - start)

    tasks = {key: asyncio.create_task(one(key, make)) for key, make in jobs.items()}
    try:
        _, pending = await asyncio.wait(tasks.values(), timeout=overall_timeout)
    except BaseException:  # the caller cancelled us: do not leave the jobs running
        for task in tasks.values():
            task.cancel()
        await asyncio.gather(*tasks.values(), return_exceptions=True)
        raise
    for task in pending:
        task.cancel()
    if pending:
        await asyncio.gather(*pending, return_exceptions=True)  # let the cancellations finish
    return {
        key: JobOutcome(key, CANCELLED, error=asyncio.CancelledError())
        if task.cancelled()
        else task.result()
        for key, task in tasks.items()
    }


class RateGate:
    """Spaces out the START of calls: never more than `per_second` starts on average.

    A semaphore limits how many calls are in flight. This limits how many calls begin. A
    requests-per-minute limit is about the second thing, so a semaphore alone cannot keep you
    under it. per_second = 0 switches the gate off.
    """

    def __init__(self, per_second: float, clock: Callable[[], float] = time.monotonic) -> None:
        self.interval = 1.0 / per_second if per_second > 0 else 0.0
        self._clock = clock
        self._next_start = 0.0

    async def wait(self) -> None:
        if not self.interval:
            return
        now = self._clock()
        start = max(now, self._next_start)
        self._next_start = start + self.interval  # no await between the read and this write
        if start > now:
            await asyncio.sleep(start - now)
