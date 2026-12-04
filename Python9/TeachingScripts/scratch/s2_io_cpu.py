"""Two kinds of waiting. Run the same eight jobs one by one, and on four threads."""

import time
from concurrent.futures import ThreadPoolExecutor

from meridian_workbench.cpu_work import note_signature


def wait_job(i: int) -> None:
    time.sleep(0.2)  # stands in for a network call: the thread waits and the CPU is idle


def cpu_job(i: int) -> str:
    return note_signature(f"note {i}", 600_000)  # about 0.2 s of hashing: the CPU is busy


def one_by_one(job):
    return lambda: [job(i) for i in range(8)]


def on_four_threads(job):
    def run():
        with ThreadPoolExecutor(max_workers=4) as pool:
            return list(pool.map(job, range(8)))

    return run


def show(label, work):
    start = time.perf_counter()
    work()
    print(f"{label:<26}{time.perf_counter() - start:5.2f} s")


show("wait, one by one", one_by_one(wait_job))
show("wait, four threads", on_four_threads(wait_job))
show("cpu, one by one", one_by_one(cpu_job))
show("cpu, four threads", on_four_threads(cpu_job))
