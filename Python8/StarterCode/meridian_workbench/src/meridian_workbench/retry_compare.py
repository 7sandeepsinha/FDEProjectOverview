"""The same retry rule written with the `tenacity` library, for side-by-side comparison.

The Workbench itself uses decorators.retry_transient. This file exists so the two can be tested
against each other (tests/test_retry_compare.py). It is not imported by the pipeline.
"""

import time
from collections.abc import Callable
from typing import Any

from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_random_exponential,
)

from meridian_workbench.retry import RETRYABLE


def tenacity_retry_transient(
    *,
    max_attempts: int,
    base: float,
    cap: float,
    sleep: Callable[[float], None] = time.sleep,
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """The same rule as retry_transient, written with tenacity."""
    return retry(
        retry=retry_if_exception_type(RETRYABLE),
        stop=stop_after_attempt(max_attempts),
        wait=wait_random_exponential(multiplier=base, max=cap),
        sleep=sleep,
        reraise=True,  # without this, tenacity raises its own RetryError instead of our error
    )
