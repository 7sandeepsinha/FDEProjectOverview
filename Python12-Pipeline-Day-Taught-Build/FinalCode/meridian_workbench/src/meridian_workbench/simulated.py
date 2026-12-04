"""Stand-ins for slow things, for measuring and teaching. EVERYTHING here is SIMULATED.

Real source pulls and real model calls wait on a network. A classroom has no network to wait on,
so these helpers wait on a clock instead. Each wait is a named constant, so a number that depends
on it can always say where it came from. The waits are shorter than real ones (a real model call
takes about a second; ours takes SIMULATED_MODEL_SECONDS), so read the ratios, not the seconds.

Nothing in the pipeline imports this file. Only bench.py, the demos and the tests do.
"""

import asyncio
import threading
import time
import tomllib
from collections import deque
from collections.abc import Mapping

from meridian_workbench.config import PROJECT_ROOT, Settings
from meridian_workbench.demo_model import demo_model
from meridian_workbench.llm_client import LlmRateLimited, LlmReply

# How long each source "takes to answer", in seconds. SIMULATED.
SIMULATED_PULL_SECONDS: dict[str, float] = {"notes": 0.30, "shipments": 0.40, "inventory": 0.25}
# How long one model call "takes to answer", in seconds. SIMULATED.
SIMULATED_MODEL_SECONDS = 0.04
LIMITS_FILE = PROJECT_ROOT / "config" / "limits.toml"


def provider_limit(model: str) -> int:
    """The simulated provider's limit, in call starts per second, from config/limits.toml."""
    with open(LIMITS_FILE, "rb") as f:
        raw = tomllib.load(f)
    return int(raw["models"][model]["requests_per_second"])


def note_id_of(prompt: str) -> str:
    """The note id that build_prompt writes into every prompt (the same rule demo_model uses)."""
    return prompt.split("exactly: ", 1)[1].split("\n", 1)[0]


def slow_model(prompt: str, settings: Settings) -> LlmReply:
    """demo_model, after a wait. It blocks its thread, like a real network call does."""
    time.sleep(SIMULATED_MODEL_SECONDS)
    return demo_model(prompt, settings)


async def async_slow_model(prompt: str, settings: Settings) -> LlmReply:
    """The same answer, but the wait is an await: other tasks run while this one waits."""
    await asyncio.sleep(SIMULATED_MODEL_SECONDS)
    return demo_model(prompt, settings)


class RateLimitedProvider:
    """A model that refuses a call with LlmRateLimited when too many STARTS fall in one second.

    It counts how many calls began in the last `window` seconds, whatever their length. That is
    how a requests-per-minute limit behaves: it does not care how many calls are in flight, only
    how many you started. Safe to call from threads and from tasks.
    """

    def __init__(self, limit: int, *, window: float = 1.0, wait: float = SIMULATED_MODEL_SECONDS):
        self.limit = limit
        self.window = window
        self.wait = wait
        self.accepted = 0
        self.rejected = 0
        self._starts: deque[float] = deque()
        self._lock = threading.Lock()

    def _admit(self) -> None:
        now = time.monotonic()
        with self._lock:
            while self._starts and now - self._starts[0] >= self.window:
                self._starts.popleft()
            if len(self._starts) >= self.limit:
                self.rejected += 1
                raise LlmRateLimited("rate limit reached (429)")
            self._starts.append(now)
            self.accepted += 1

    def __call__(self, prompt: str, settings: Settings) -> LlmReply:
        self._admit()
        time.sleep(self.wait)
        return demo_model(prompt, settings)

    async def acall(self, prompt: str, settings: Settings) -> LlmReply:
        self._admit()
        await asyncio.sleep(self.wait)
        return demo_model(prompt, settings)


class FlakyModel:
    """A model that fails on purpose for chosen notes: {note_id: [error, error, ...]}.

    The n-th call about a note raises the n-th error in its list; once the list is used up the
    note is answered normally. Calls are counted per note, so tests can say exactly what happened.
    """

    def __init__(self, faults: Mapping[str, list[Exception]], *, wait: float = 0.0) -> None:
        self.faults = {note: list(errors) for note, errors in faults.items()}
        self.wait = wait
        self.calls: dict[str, int] = {}
        self._lock = threading.Lock()

    def _next_fault(self, prompt: str) -> Exception | None:
        note = note_id_of(prompt)
        with self._lock:
            self.calls[note] = self.calls.get(note, 0) + 1
            pending = self.faults.get(note)
            return pending.pop(0) if pending else None

    def __call__(self, prompt: str, settings: Settings) -> LlmReply:
        fault = self._next_fault(prompt)
        time.sleep(self.wait)
        if fault is not None:
            raise fault
        return demo_model(prompt, settings)

    async def acall(self, prompt: str, settings: Settings) -> LlmReply:
        fault = self._next_fault(prompt)
        await asyncio.sleep(self.wait)
        if fault is not None:
            raise fault
        return demo_model(prompt, settings)
