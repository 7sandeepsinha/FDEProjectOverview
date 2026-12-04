"""One CPU-heavy transform: one process, or a pool of two. Measure, do not guess."""

import time

from meridian_workbench.procs import signatures_parallel, signatures_sequential

TEXTS = [f"Carrier reports a delay at the sorting hub, case {i}" for i in range(200)]


def seconds(work) -> float:
    start = time.perf_counter()
    work()
    return time.perf_counter() - start


if __name__ == "__main__":  # a process pool needs this guard on macOS and Windows
    print(
        f"{'rounds per note':>16} {'one process':>12} {'2 procs, chunk 1':>17} {'2 procs, chunk 50':>18}"
    )
    for rounds in (100, 5_000, 100_000):
        one = seconds(lambda: signatures_sequential(TEXTS, rounds))
        small = seconds(lambda: signatures_parallel(TEXTS, rounds, workers=2, chunksize=1))
        big = seconds(lambda: signatures_parallel(TEXTS, rounds, workers=2, chunksize=50))
        print(f"{rounds:>16,} {one:>11.3f}s {small:>16.3f}s {big:>17.3f}s")
    same = signatures_sequential(TEXTS, 100) == signatures_parallel(
        TEXTS, 100, workers=2, chunksize=50
    )
    print("same answers, same order:", same)
