"""Two decorators. One counts calls; the other retries only the failures worth retrying.

Both keep the wrapped function's name and docstring (functools), so logs and errors still name
the real function.
"""

import functools
import random
import time
from collections.abc import Callable
from typing import Generic, ParamSpec, TypeVar

from meridian_workbench.retry import call_with_retry

P = ParamSpec("P")
T = TypeVar("T")


class count_calls(Generic[P, T]):  # lower case on purpose: used like a function
    """Wrap a function and remember how many times it was called (see the `calls` attribute)."""

    def __init__(self, function: Callable[P, T]) -> None:
        functools.update_wrapper(self, function)
        self._function = function
        self.calls = 0

    def __call__(self, *args: P.args, **kwargs: P.kwargs) -> T:
        self.calls += 1  # counted before the call, so a call that raises is still counted
        return self._function(*args, **kwargs)


def retry_transient(
    *,
    max_attempts: int,
    base: float,
    cap: float,
    rng: random.Random | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> Callable[[Callable[P, T]], Callable[P, T]]:
    """A decorator that takes settings. Calling it returns the real decorator.

    Only the errors listed in retry.RETRYABLE are retried. Anything else passes straight through.
    """
    generator = rng or random.Random()

    def decorator(function: Callable[P, T]) -> Callable[P, T]:
        @functools.wraps(function)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
            return call_with_retry(
                lambda: function(*args, **kwargs),
                max_attempts=max_attempts,
                base=base,
                cap=cap,
                rng=generator,
                sleep=sleep,
            )

        return wrapper

    return decorator
