"""The event loop in five small steps. Every wait here is a clock, so the numbers are exact."""

import asyncio
import time


async def fetch(name: str, seconds: float = 0.2) -> str:
    await asyncio.sleep(seconds)  # "I am waiting: run something else meanwhile"
    return name


async def blocked(name: str) -> str:
    time.sleep(0.2)  # a blocking wait: nothing else can run
    return name


async def timed(label: str, work) -> None:
    start = time.perf_counter()
    result = await work
    print(f"{label:<34}{time.perf_counter() - start:5.2f} s  {result}")


async def main() -> None:
    coroutine = fetch("a")
    print("1. calling an async def runs nothing yet:", type(coroutine).__name__)
    print("   awaiting it runs it:", await coroutine)

    async def one_by_one() -> list[str]:
        return [await fetch(n) for n in "abcde"]

    await timed("2. five awaits, one after another", one_by_one())
    await timed("3. five at once with gather", asyncio.gather(*(fetch(n) for n in "abcde")))
    await timed("4. gather, but each one BLOCKS", asyncio.gather(*(blocked(n) for n in "abcde")))

    try:
        async with asyncio.timeout(0.1):
            await fetch("slow", 0.5)
    except TimeoutError:
        print("5. asyncio.timeout(0.1) raised TimeoutError after the wait was cut short")

    in_flight = peak = 0
    gate = asyncio.Semaphore(2)

    async def limited(name: str) -> str:
        nonlocal in_flight, peak
        async with gate:
            in_flight += 1
            peak = max(peak, in_flight)
            await asyncio.sleep(0.2)
            in_flight -= 1
            return name

    await timed("6. six tasks, Semaphore(2)", asyncio.gather(*(limited(n) for n in "abcdef")))
    print("   most in flight at once:", peak)


asyncio.run(main())
