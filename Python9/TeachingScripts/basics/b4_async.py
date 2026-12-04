"""Warm-up 4: asyncio on the same job: is a number even? One thread, many waits."""

import asyncio
import time


async def is_even(n: int) -> bool:
    await asyncio.sleep(0.2)  # "I am waiting: run something else meanwhile"
    return n % 2 == 0


async def is_even_blocking(n: int) -> bool:
    time.sleep(0.2)  # THE MISTAKE: a blocking wait inside a coroutine freezes everything
    return n % 2 == 0


async def timed(label: str, work) -> None:
    start = time.perf_counter()
    result = await work
    print(f"{label:<34}{time.perf_counter() - start:5.2f} s  {result}")


async def main() -> None:
    coroutine = is_even(4)  # calling an async def does NOT run it
    print("1. what we got back:", type(coroutine).__name__)
    print("   awaiting it runs it:", await coroutine)

    numbers = [1, 2, 3, 4, 5]

    async def one_by_one() -> list[bool]:
        return [await is_even(n) for n in numbers]

    await timed("2. five awaits, one after another", one_by_one())
    await timed("3. five at once with gather", asyncio.gather(*(is_even(n) for n in numbers)))
    await timed("4. gather, but each BLOCKS", asyncio.gather(*(is_even_blocking(n) for n in numbers)))

    try:
        async with asyncio.timeout(0.1):  # give up after 0.1 s and CANCEL the wait
            await asyncio.sleep(0.5)
    except TimeoutError:
        print("5. asyncio.timeout cut the wait short")

    in_flight = peak = 0
    door = asyncio.Semaphore(2)  # at most 2 places

    async def limited(n: int) -> bool:
        nonlocal in_flight, peak
        async with door:  # wait here until a place is free
            in_flight += 1
            peak = max(peak, in_flight)
            answer = await is_even(n)
            in_flight -= 1
            return answer

    await timed("6. six jobs, Semaphore(2)", asyncio.gather(*(limited(n) for n in range(6))))
    print("   most in flight at once:", peak)


asyncio.run(main())  # starts the event loop, runs main(), stops the loop
