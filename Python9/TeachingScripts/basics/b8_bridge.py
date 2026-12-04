"""Warm-up 8: use ordinary blocking code from async code, by running it on a thread."""

import asyncio
import time
from concurrent.futures import ThreadPoolExecutor


def is_even_blocking(n: int) -> bool:
    time.sleep(0.2)  # a normal function that blocks, like a real client library does
    return n % 2 == 0


async def main() -> None:
    loop = asyncio.get_running_loop()
    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=5) as pool:
        # run_in_executor hands the blocking call to a pool thread and gives back something awaitable
        jobs = [loop.run_in_executor(pool, is_even_blocking, n) for n in range(5)]
        answers = await asyncio.gather(*jobs)
    print(answers, f"{time.perf_counter() - start:.2f} s (five 0.2 s waits, overlapped)")


asyncio.run(main())
