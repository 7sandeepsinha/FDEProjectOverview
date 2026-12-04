"""Warm-up 1: waiting vs computing, with the simplest job there is: is a number even?"""

import time
from concurrent.futures import ThreadPoolExecutor

NUMBERS = [1, 2, 3, 4, 5, 6, 7, 8]


def is_even_waiting(n: int) -> bool:
    time.sleep(0.2)  # pretend we ask a slow server "is n even?" -> the program just WAITS
    return n % 2 == 0


def is_even_computing(n: int) -> bool:
    total = 0
    for i in range(2_000_000):  # pretend the answer needs real work -> the CPU is BUSY
        total += i
    return n % 2 == 0


def show(label: str, work) -> None:
    start = time.perf_counter()
    work()
    print(f"{label:<28}{time.perf_counter() - start:5.2f} s")


def one_by_one(job):
    return lambda: [job(n) for n in NUMBERS]


def on_four_threads(job):
    def run():
        with ThreadPoolExecutor(max_workers=4) as pool:
            return list(pool.map(job, NUMBERS))

    return run


show("waiting, one by one", one_by_one(is_even_waiting))
show("waiting, four threads", on_four_threads(is_even_waiting))
show("computing, one by one", one_by_one(is_even_computing))
show("computing, four threads", on_four_threads(is_even_computing))
