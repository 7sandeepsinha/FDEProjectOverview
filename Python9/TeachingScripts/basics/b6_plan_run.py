"""Warm-up 6: plan first, run second, verify last. Job: is n even? (with a cache and a cap)."""

import asyncio
import random

CACHE = {4: True}  # numbers we already answered earlier
CAP = 3  # we may pay for only three real calls


def plan(n: int, budget: dict[str, int]):
    """Decide EVERYTHING that needs no waiting. Plain Python, in order, never awaits."""
    if n < 0:
        return "skipped: negative"  # decision 1: not worth a call
    if n in CACHE:
        return CACHE[n]  # decision 2: we already know
    if budget["left"] == 0:
        return "refused: cap reached"  # decision 3: no room under the cap
    budget["left"] -= 1  # take a place NOW, in order: so the cap is the same on every run
    return None  # None means: this one needs a real call


async def call(n: int) -> bool:
    await asyncio.sleep(random.uniform(0, 0.05))  # calls finish in a random order
    return n % 2 == 0


def verify(numbers: list[int], slots: list) -> None:
    assert len(slots) == len(numbers), "something was lost or doubled"
    for n, answer in zip(numbers, slots):
        if isinstance(answer, bool):
            assert answer == (n % 2 == 0), f"answer for {n} belongs to someone else"


async def run_once() -> list:
    numbers = [-1, 4, 1, 2, 3, 6, 8]
    budget = {"left": CAP}
    slots: list = [None] * len(numbers)  # one slot per number, in the original order
    waiting: dict[int, int] = {}  # slot position -> the number that needs a call
    for position, n in enumerate(numbers):  # PLAN, in order
        planned = plan(n, budget)
        if planned is None:
            waiting[position] = n
        else:
            slots[position] = planned
    answers = await asyncio.gather(*(call(n) for n in waiting.values()))  # RUN, together
    for position, answer in zip(waiting, answers):  # put each answer into ITS slot
        slots[position] = answer
    verify(numbers, slots)  # VERIFY
    return slots


for attempt in (1, 2, 3):
    print(f"run {attempt}:", asyncio.run(run_once()))
