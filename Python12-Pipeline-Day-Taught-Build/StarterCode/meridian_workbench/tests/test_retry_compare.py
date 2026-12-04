"""The hand-built retry and the tenacity version follow the same rule."""

import random

import pytest
from tenacity import wait_random_exponential

from meridian_workbench.decorators import count_calls, retry_transient
from meridian_workbench.errors import MalformedRecord
from meridian_workbench.llm_client import LlmRateLimited, LlmTimeout, MissingApiKeyError
from meridian_workbench.retry import backoff_delay
from meridian_workbench.retry_compare import tenacity_retry_transient

pytestmark = pytest.mark.unit


def failing(error: Exception, times: int) -> count_calls[[], str]:
    state = {"left": times}

    def operation() -> str:
        if state["left"] > 0:
            state["left"] -= 1
            raise error
        return "ok"

    return count_calls(operation)


def both(max_attempts: int = 3) -> list[tuple[str, list[float], object]]:
    """Build the two decorators with the same settings; each records its own waits."""
    waits_a: list[float] = []
    waits_b: list[float] = []
    mine = retry_transient(
        max_attempts=max_attempts, base=0.5, cap=8.0, rng=random.Random(3), sleep=waits_a.append
    )
    theirs = tenacity_retry_transient(
        max_attempts=max_attempts, base=0.5, cap=8.0, sleep=waits_b.append
    )
    return [("hand-built", waits_a, mine), ("tenacity", waits_b, theirs)]


@pytest.mark.parametrize("which", [0, 1])
def test_transient_errors_are_retried_then_succeed(which: int) -> None:
    name, waits, decorator = both()[which]
    operation = failing(LlmTimeout("slow"), 2)
    assert decorator(operation)() == "ok"  # type: ignore[operator]
    assert operation.calls == 3, name
    assert len(waits) == 2


@pytest.mark.parametrize("which", [0, 1])
def test_out_of_attempts_raises_the_original_error(which: int) -> None:
    _, waits, decorator = both()[which]
    operation = failing(LlmRateLimited("429"), 10)
    with pytest.raises(LlmRateLimited):
        decorator(operation)()  # type: ignore[operator]
    assert operation.calls == 3
    assert len(waits) == 2  # no wait after the last attempt


@pytest.mark.parametrize("which", [0, 1])
@pytest.mark.parametrize("error", [MissingApiKeyError("no key"), MalformedRecord("bad row")])
def test_other_errors_are_never_retried(which: int, error: Exception) -> None:
    _, waits, decorator = both()[which]
    operation = failing(error, 10)
    with pytest.raises(type(error)):
        decorator(operation)()  # type: ignore[operator]
    assert operation.calls == 1 and waits == []


def test_tenacity_waits_stay_under_the_same_ceiling() -> None:
    from tenacity import RetryCallState

    wait = wait_random_exponential(multiplier=0.5, max=8.0)
    for attempt in range(1, 8):
        state = RetryCallState(retry_object=None, fn=None, args=(), kwargs={})  # type: ignore[arg-type]
        state.attempt_number = attempt
        ceiling = min(8.0, 0.5 * 2 ** (attempt - 1))
        mine = backoff_delay(attempt, 0.5, 8.0, random.Random(attempt))
        assert 0 <= wait(state) <= ceiling
        assert 0 <= mine <= ceiling


def test_the_two_differ_when_max_attempts_is_zero() -> None:
    # hand-built: a clear error. tenacity: it quietly makes one attempt.
    with pytest.raises(ValueError, match="at least 1"):
        retry_transient(max_attempts=0, base=0.5, cap=8.0)(lambda: "x")()
    assert tenacity_retry_transient(max_attempts=0, base=0.5, cap=8.0)(lambda: "x")() == "x"
