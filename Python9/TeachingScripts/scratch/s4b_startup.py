"""What does a pool cost before it does any work? Start it, and run one tiny job."""

import multiprocessing
import time
from concurrent.futures import ProcessPoolExecutor

from meridian_workbench.cpu_work import note_signature

if __name__ == "__main__":
    start = time.perf_counter()
    note_signature("x", 1)
    print(f"the tiny job in this process:        {time.perf_counter() - start:.6f} s")
    for method in ("fork", "spawn"):  # Linux starts with fork; macOS and Windows start with spawn
        context = multiprocessing.get_context(method)
        start = time.perf_counter()
        with ProcessPoolExecutor(max_workers=2, mp_context=context) as pool:
            pool.submit(note_signature, "x", 1).result()
        print(f"pool of 2 ({method}), first answer back: {time.perf_counter() - start:.3f} s")
