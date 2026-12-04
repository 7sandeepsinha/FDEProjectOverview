"""Warm-up 5: the quiet bug (answers beside the wrong question) and the fix (a keyed result)."""

import asyncio
import random
from dataclasses import dataclass


async def is_even(n: int) -> bool:
    await asyncio.sleep(random.uniform(0, 0.05))  # jobs finish in a random order
    if n == 7:
        raise ConnectionError("the server refused 7")
    return n % 2 == 0


async def naive() -> None:
    numbers = list(range(1, 7))
    answers = []
    for finished in asyncio.as_completed([is_even(n) for n in numbers]):
        answers.append(await finished)  # FINISH order
    wrong = sum(1 for n, a in zip(numbers, answers) if a != (n % 2 == 0))
    print(f"naive zip: {wrong} of {len(numbers)} numbers got another number's answer")


@dataclass(frozen=True)
class Outcome:
    """A result that carries its own key, status, value or error. Never anonymous."""

    key: int
    status: str  # "OK" or "FAILED"
    value: bool | None = None
    error: Exception | None = None


async def keyed(n: int) -> Outcome:
    try:
        return Outcome(n, "OK", value=await is_even(n))
    except Exception as error:  # a failure becomes DATA, so the others can finish
        return Outcome(n, "FAILED", error=error)


async def main() -> None:
    await naive()
    outcomes = await asyncio.gather(*(keyed(n) for n in [1, 2, 7, 4]))
    for o in outcomes:
        print(f"  {o.key}: {o.status:<6} {o.value if o.status == 'OK' else o.error!r}")


asyncio.run(main())
