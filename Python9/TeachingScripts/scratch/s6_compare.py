"""Three ways to wait for three cases: gather, TaskGroup, run_bounded. One case fails, one is slow."""

import asyncio
import time

from meridian_workbench.aio import run_bounded


async def case(case_id: str, seconds: float, fail: bool = False) -> str:
    await asyncio.sleep(seconds)
    if fail:
        raise ConnectionError(f"{case_id} refused the connection after {seconds} s")
    return f"{case_id} done"


JOBS = {
    "C-1002": lambda: case("C-1002", 0.01),
    "C-1004": lambda: case("C-1004", 0.05, fail=True),
    "C-1005": lambda: case("C-1005", 2.0),  # would take two seconds
}


async def main() -> None:
    print("A. plain gather: the first error is raised and the other two results are not returned")
    try:
        await asyncio.gather(*(make() for make in JOBS.values()))
    except ConnectionError as error:
        print("  ", error, "and nothing else came back")

    print("B. TaskGroup: the first error cancels its siblings and is raised as an ExceptionGroup")
    try:
        async with asyncio.TaskGroup() as group:
            tasks = {key: group.create_task(make()) for key, make in JOBS.items()}
    except* ConnectionError as errors:
        print("  ", errors.exceptions[0], "; C-1005 was cancelled:", tasks["C-1005"].cancelled())

    print("C. run_bounded: one outcome per case_id, whatever happened (overall deadline 0.3 s)")
    start = time.perf_counter()
    outcomes = await run_bounded(JOBS, limit=3, overall_timeout=0.3)
    for key, o in outcomes.items():
        what = o.value if o.status == "OK" else type(o.error).__name__
        print(f"   {key} {o.status:<9} {what}")
    print(f"   returned after {time.perf_counter() - start:.2f} s, not 2.0")


asyncio.run(main())
