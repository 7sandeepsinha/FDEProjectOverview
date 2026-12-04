"""Warm-up 3: a process pool. Count the even numbers below a limit: pure computing."""

import time
from concurrent.futures import ProcessPoolExecutor
from functools import partial


def count_evens(limit: int) -> int:
    count = 0
    for n in range(limit):
        if n % 2 == 0:
            count += 1
    return count


def count_evens_in(limit: int, start: int) -> int:  # two arguments, so we can use partial below
    return sum(1 for n in range(start, start + limit) if n % 2 == 0)


def seconds(work) -> float:
    start = time.perf_counter()
    work()
    return time.perf_counter() - start


if __name__ == "__main__":  # REQUIRED for a process pool on macOS and Windows (they use "spawn")
    big = [6_000_000] * 4  # four heavy jobs
    small = [10] * 4  # four tiny jobs

    def pool_run(limits, chunksize=1):
        with ProcessPoolExecutor(max_workers=2) as pool:
            return list(pool.map(count_evens, limits, chunksize=chunksize))

    for label, limits in (("heavy jobs", big), ("tiny jobs", small)):
        one = seconds(lambda: [count_evens(x) for x in limits])
        many = seconds(lambda: pool_run(limits))
        print(f"{label:<12} one process {one:6.3f} s   pool of 2 {many:6.3f} s")

    # partial() fixes one argument ahead of time, so pool.map can send a one-argument function.
    add_start = partial(count_evens_in, start=1)
    print("same answers, same order:", [add_start(100)] == [count_evens_in(100, 1)])
