"""Warm-up 6: a semaphore limits calls IN FLIGHT. A gate limits calls STARTED per second."""

import asyncio
import time


class Gate:
    """Hands out start times, one every 1/per_second seconds."""

    def __init__(self, per_second: float) -> None:
        self.interval = 1 / per_second
        self.next_start = 0.0

    async def wait(self) -> None:
        now = time.monotonic()
        start = max(now, self.next_start)  # when may I go?
        self.next_start = start + self.interval  # the next one goes one interval later
        if start > now:
            await asyncio.sleep(start - now)  # no await between the read and the write above


async def call(starts: list[float], gate: Gate | None) -> None:
    if gate:
        await gate.wait()
    starts.append(time.monotonic())
    await asyncio.sleep(0.05)  # the "call"


async def run(label: str, gate: Gate | None) -> None:
    starts: list[float] = []
    door = asyncio.Semaphore(8)  # 8 in flight, in BOTH runs

    async def one() -> None:
        async with door:
            await call(starts, gate)

    begin = time.monotonic()
    await asyncio.gather(*(one() for _ in range(40)))
    took = time.monotonic() - begin
    print(f"{label:<22} {took:5.2f} s   starts per second: {len(starts) / took:5.0f}")


async def main() -> None:
    await run("Semaphore(8) only", None)
    await run("Semaphore(8) + Gate(50)", Gate(per_second=50))


asyncio.run(main())
