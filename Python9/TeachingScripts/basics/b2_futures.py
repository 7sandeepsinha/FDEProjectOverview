"""Warm-up 2: submit, as_completed, map, result(timeout), and keeping the name with the future."""

import time
from concurrent.futures import ThreadPoolExecutor, as_completed


def check_even(n: int) -> str:
    time.sleep(0.5 - n * 0.1)  # bigger numbers answer FASTER, so the finish order is 3, 2, 1
    if n == 2:
        raise ValueError("two is a troublemaker")  # one job fails on purpose
    return f"{n} is {'even' if n % 2 == 0 else 'odd'}"


with ThreadPoolExecutor(max_workers=3) as pool:
    # submit() returns a Future at once. It stands for "an answer that has not arrived yet".
    futures = {pool.submit(check_even, n): n for n in (1, 2, 3)}  # future -> the number we asked

    print("as_completed: FINISH order, so we look the name up in the dict")
    for future in as_completed(futures):
        n = futures[future]
        error = future.exception()  # None when the job worked
        print(f"  asked {n}:", f"FAILED ({error})" if error else future.result())

print("map: SUBMIT order, and the first error is raised when you reach it")
with ThreadPoolExecutor(max_workers=3) as pool:
    try:
        for answer in pool.map(check_even, (1, 2, 3)):
            print(" ", answer)
    except ValueError as error:
        print("  stopped:", error, "(the answer for 3 is never read)")

print("a timeout stops the WAITING, not the thread")
pool = ThreadPoolExecutor(max_workers=1)
slow = pool.submit(time.sleep, 1.0)
try:
    slow.result(timeout=0.2)
except TimeoutError:
    print("  gave up after 0.2 s; still running:", slow.running())
pool.shutdown(wait=True)
print("  finished anyway; done:", slow.done())
