"""Threads, processes and asyncio on their own: the keyed results, the failures and the limits."""

import asyncio
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from meridian_workbench.aio import CANCELLED, FAILED, OK, RateGate, run_bounded
from meridian_workbench.config import Settings
from meridian_workbench.errors import MissingSource
from meridian_workbench.procs import signatures_parallel, signatures_sequential
from meridian_workbench.sources import PullOutcome, pull, pull_lookups, pull_threaded

pytestmark = pytest.mark.unit


def waiter(name: str, seconds: float, fail: bool = False) -> Callable[[], str]:
    def run() -> str:
        time.sleep(seconds)
        if fail:
            raise ConnectionError(f"{name} refused")
        return f"{name} rows"

    return run


# ---- threads: independent source pulls ----


def test_threaded_pulls_keep_each_answer_under_its_own_name() -> None:
    pulls = {"notes": waiter("notes", 0.15), "shipments": waiter("shipments", 0.01)}
    outcomes = pull_threaded(pulls, max_workers=2)
    assert list(outcomes) == ["notes", "shipments"]  # the caller's order, not the finish order
    assert outcomes["notes"].get() == "notes rows"
    assert outcomes["shipments"].get() == "shipments rows"


def test_one_failed_pull_does_not_hide_the_others() -> None:
    pulls = {
        "notes": waiter("notes", 0.01),
        "shipments": waiter("shipments", 0.01, fail=True),
        "inventory": waiter("inventory", 0.01),
    }
    outcomes = pull_threaded(pulls, max_workers=3)
    assert [o.ok for o in outcomes.values()] == [True, False, True]
    assert isinstance(outcomes["shipments"].error, ConnectionError)
    with pytest.raises(ConnectionError):
        outcomes["shipments"].get()


def test_a_pull_that_misses_the_timeout_is_reported_not_dropped() -> None:
    pulls = {"notes": waiter("notes", 0.01), "shipments": waiter("shipments", 0.5)}
    outcomes = pull_threaded(pulls, max_workers=2, timeout=0.1)
    assert outcomes["notes"].ok
    assert isinstance(outcomes["shipments"].error, TimeoutError)


def test_waiting_pulls_finish_in_the_time_of_the_slowest() -> None:
    pulls = {f"p{i}": waiter(f"p{i}", 0.1) for i in range(4)}
    start = time.perf_counter()
    pull(pulls, workers=4)
    assert time.perf_counter() - start < 0.25  # one after another it would be 0.4


def test_one_worker_means_one_after_another() -> None:
    pulls = {"a": waiter("a", 0.05), "b": waiter("b", 0.05)}
    start = time.perf_counter()
    outcomes = pull(pulls, workers=1)
    assert time.perf_counter() - start >= 0.1
    assert all(o.ok for o in outcomes.values())


def test_pull_outcome_get_returns_the_value_or_raises_the_error() -> None:
    assert PullOutcome("x", value=3).get() == 3
    with pytest.raises(ValueError):
        PullOutcome("x", error=ValueError("bad")).get()


def test_threaded_lookups_equal_sequential_lookups(data_dir: Path) -> None:
    one = pull_lookups(data_dir, workers=1)
    three = pull_lookups(data_dir, workers=3)
    for name in ("notes", "shipments", "inventory"):
        assert one[name][0] == three[name][0]  # the data
        assert one[name][1].accepted == three[name][1].accepted  # the ledger


def test_a_failed_lookup_raises_the_first_failure_in_the_fixed_order(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom_inventory(path: Path) -> None:
        raise MissingSource("inventory.csv is gone")

    def boom_notes(path: Path) -> None:
        raise MissingSource("notes.json is gone")

    monkeypatch.setattr("meridian_workbench.sources.load_inventory", boom_inventory)
    monkeypatch.setattr("meridian_workbench.sources.load_notes", boom_notes)
    with pytest.raises(MissingSource, match="notes.json"):  # notes come before inventory
        pull_lookups(data_dir, workers=3)


# ---- processes: one CPU-heavy transform ----


def test_a_process_pool_gives_the_same_answers_in_the_same_order() -> None:
    texts = [f"note number {i}" for i in range(12)]
    assert signatures_parallel(texts, 50, workers=2, chunksize=3) == signatures_sequential(
        texts, 50
    )


# ---- asyncio: bounded, keyed, cancellable ----


async def job(seconds: float, fail: bool = False) -> str:
    await asyncio.sleep(seconds)
    if fail:
        raise ConnectionError("refused")
    return "done"


def test_run_bounded_never_has_more_than_limit_in_flight() -> None:
    state = {"now": 0, "peak": 0}

    async def counted() -> str:
        state["now"] += 1
        state["peak"] = max(state["peak"], state["now"])
        await asyncio.sleep(0.01)
        state["now"] -= 1
        return "ok"

    jobs = {f"C-{i}": counted for i in range(20)}
    outcomes = asyncio.run(run_bounded(jobs, limit=3))
    assert state["peak"] == 3
    assert list(outcomes) == list(jobs)
    assert all(o.status == OK for o in outcomes.values())


def test_a_failing_job_is_an_outcome_and_the_others_still_finish() -> None:
    jobs = {
        "C-1": lambda: job(0.01),
        "C-2": lambda: job(0.01, fail=True),
        "C-3": lambda: job(0.02),
    }
    outcomes = asyncio.run(run_bounded(jobs, limit=2))
    assert [o.status for o in outcomes.values()] == [OK, FAILED, OK]
    assert isinstance(outcomes["C-2"].error, ConnectionError)
    assert outcomes["C-3"].value == "done"


def test_a_job_timeout_is_one_outcome_not_a_crash() -> None:
    jobs = {"fast": lambda: job(0.01), "slow": lambda: job(1.0)}
    outcomes = asyncio.run(run_bounded(jobs, limit=2, job_timeout=0.1))
    assert outcomes["fast"].status == OK
    assert outcomes["slow"].status == "TIMEOUT"


def test_an_overall_deadline_keeps_finished_work_and_names_the_cancelled() -> None:
    jobs = {"done": lambda: job(0.01), "late": lambda: job(2.0)}
    start = time.perf_counter()
    outcomes = asyncio.run(run_bounded(jobs, limit=2, overall_timeout=0.2))
    assert time.perf_counter() - start < 1.0  # we did not wait for the late job
    assert outcomes["done"].status == OK
    assert outcomes["late"].status == CANCELLED


def test_a_blocking_call_inside_a_coroutine_freezes_every_other_task() -> None:
    async def blocked() -> None:
        time.sleep(0.05)  # the mistake: a blocking wait inside async code

    async def run() -> float:
        start = time.perf_counter()
        await asyncio.gather(*(blocked() for _ in range(4)))
        return time.perf_counter() - start

    assert asyncio.run(run()) >= 0.2  # four 0.05 s waits, one after another


def test_the_rate_gate_spaces_out_starts() -> None:
    async def run() -> float:
        gate = RateGate(per_second=50)  # one start every 0.02 s
        start = time.perf_counter()
        await asyncio.gather(*(gate.wait() for _ in range(6)))
        return time.perf_counter() - start

    assert asyncio.run(run()) >= 0.09  # six starts need five gaps of 0.02 s


def test_run_bounded_with_nothing_to_run_returns_nothing() -> None:
    assert asyncio.run(run_bounded({}, limit=3)) == {}


def test_a_gate_set_to_zero_never_waits() -> None:
    async def run() -> float:
        gate = RateGate(per_second=0)
        start = time.perf_counter()
        await asyncio.gather(*(gate.wait() for _ in range(100)))
        return time.perf_counter() - start

    assert asyncio.run(run()) < 0.05


def test_settings_carry_the_concurrency_controls(settings_for: Callable[..., Settings]) -> None:
    from meridian_workbench.config import load_settings

    real = load_settings()
    assert (real.source_workers, real.max_concurrency, real.requests_per_second) == (3, 8, 80.0)
    off = settings_for()
    assert (off.source_workers, off.max_concurrency, off.requests_per_second) == (1, 1, 0.0)
