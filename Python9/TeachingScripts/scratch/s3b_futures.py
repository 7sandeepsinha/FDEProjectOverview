"""The four ways to wait for a thread pool, on three named pulls."""

import time
from concurrent.futures import ThreadPoolExecutor, as_completed


def pull(name: str, seconds: float, fail: bool = False) -> str:
    time.sleep(seconds)
    if fail:
        raise ConnectionError(f"{name} refused the connection")
    return f"{name} rows"


PULLS = [("notes", 0.30, False), ("shipments", 0.40, True), ("inventory", 0.10, False)]

print("1. submit + as_completed: results come in FINISH order, so keep the name with the future")
with ThreadPoolExecutor(max_workers=3) as pool:
    futures = {pool.submit(pull, *args): args[0] for args in PULLS}
    for future in as_completed(futures):
        name = futures[future]
        error = future.exception()
        print(f"   {name:<10}", "FAILED: " + str(error) if error else future.result())

print("2. map: results come in SUBMIT order; the first error is raised when you reach it")
with ThreadPoolExecutor(max_workers=3) as pool:
    results = pool.map(lambda args: pull(*args), PULLS)
    try:
        for name, value in zip(["notes", "shipments", "inventory"], results):
            print(f"   {name:<10}", value)
    except ConnectionError as error:
        print("   stopped at the first error:", error, "(inventory's answer is never read)")

print("3. a timeout stops the WAITING, not the thread")
pool = ThreadPoolExecutor(max_workers=1)
slow = pool.submit(pull, "shipments", 1.0)
start = time.perf_counter()
try:
    slow.result(timeout=0.2)
except TimeoutError:
    print(f"   gave up after {time.perf_counter() - start:.2f} s; still running: {slow.running()}")
pool.shutdown(wait=True)
print(
    f"   the thread finished anyway: done={slow.done()} after {time.perf_counter() - start:.2f} s"
)
