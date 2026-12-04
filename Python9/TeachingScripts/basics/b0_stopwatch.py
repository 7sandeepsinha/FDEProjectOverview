"""Warm-up 0: the stopwatch we use in every demo today. Job: is a number even?"""

import time


def is_even(n: int) -> bool:
    time.sleep(0.1)  # pretend each answer takes a tenth of a second
    return n % 2 == 0


def show(label: str, work) -> None:
    start = time.perf_counter()  # a stopwatch: only differences between two readings mean anything
    work()  # `work` is a function we are handed and call later (a "callable")
    print(f"{label:<20}{time.perf_counter() - start:5.2f} s")


show("three checks", lambda: [is_even(n) for n in (1, 2, 3)])
show("six checks", lambda: [is_even(n) for n in range(6)])
