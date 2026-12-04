"""Pull the three lookup files one by one and on three threads, with and without a wait."""

import time
from pathlib import Path

from meridian_workbench.simulated import SIMULATED_PULL_SECONDS
from meridian_workbench.sources import pull_lookups

DATA = Path("scratch/export")


def seconds(workers: int, delays: dict[str, float] | None) -> float:
    start = time.perf_counter()
    pull_lookups(DATA, workers=workers, delays=delays)
    return time.perf_counter() - start


print("real files only (parsing is CPU work):")
print(f"  one by one     {seconds(1, None):5.2f} s")
print(f"  three threads  {seconds(3, None):5.2f} s")
print("with a SIMULATED wait per source (notes 0.30, shipments 0.40, inventory 0.25):")
print(f"  one by one     {seconds(1, SIMULATED_PULL_SECONDS):5.2f} s")
print(f"  three threads  {seconds(3, SIMULATED_PULL_SECONDS):5.2f} s")
