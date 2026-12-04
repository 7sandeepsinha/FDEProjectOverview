"""Decorators: count_calls, retry_transient, and what happens when they are stacked."""

import random

import pytest

from meridian_workbench.decorators import count_calls, retry_transient
from meridian_workbench.errors import MalformedRecord
from meridian_workbench.llm_client import LlmTimeout

pytestmark = pytest.mark.unit


def test_count_calls_counts_and_keeps_the_name_and_docstring() -> None:
    @count_calls
    def add(a: int, b: int) -> int:
        """Add two numbers."""
        return a + b

    assert add(1, 2) == 3 and add(b=5, a=1) == 6
    assert add.calls == 2
    assert getattr(add, "__name__") == "add" and add.__doc__ == "Add two numbers."


def test_count_calls_counts_a_call_that_raises() -> None:
    @count_calls
    def boom() -> None:
        raise ValueError("no")

    with pytest.raises(ValueError):
        boom()
    assert boom.calls == 1


def make_flaky(failures: int) -> count_calls[[], str]:
    state = {"left": failures}

    def flaky() -> str:
        if state["left"] > 0:
            state["left"] -= 1
            raise LlmTimeout("slow")
        return "ok"

    return count_calls(flaky)


def test_retry_transient_retries_then_succeeds() -> None:
    waits: list[float] = []
    flaky = make_flaky(2)
    guarded = retry_transient(
        max_attempts=3, base=0.5, cap=8.0, rng=random.Random(1), sleep=waits.append
    )(flaky)
    assert guarded() == "ok"
    assert flaky.calls == 3 and len(waits) == 2


def test_retry_transient_never_retries_bad_data() -> None:
    calls = count_calls(lambda: (_ for _ in ()).throw(MalformedRecord("bad row")))
    guarded = retry_transient(max_attempts=3, base=0.5, cap=8.0, sleep=lambda s: None)(calls)
    with pytest.raises(MalformedRecord):
        guarded()
    assert calls.calls == 1


def test_retry_transient_keeps_the_function_name() -> None:
    @retry_transient(max_attempts=2, base=0.1, cap=1.0, sleep=lambda s: None)
    def fetch() -> str:
        """Fetch something."""
        return "x"

    assert fetch.__name__ == "fetch" and fetch.__doc__ == "Fetch something."


def test_stacking_order_decides_what_the_counter_counts() -> None:
    def settings() -> object:
        return dict(max_attempts=3, base=0.1, cap=1.0, sleep=lambda s: None)

    # counter INSIDE the retry: it sees every attempt
    inner = make_flaky(2)
    retry_transient(**settings())(inner)()  # type: ignore[arg-type]
    assert inner.calls == 3

    # counter OUTSIDE the retry: it sees one call, however many attempts happened inside
    outer = count_calls(retry_transient(**settings())(make_flaky(2)))  # type: ignore[arg-type]
    outer()
    assert outer.calls == 1
