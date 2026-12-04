"""One door to the model. Every call goes through it, so every call is timed, retried the same
way, counted and logged the same way.

What a trace keeps: a short hash of the prompt, the prompt version and the model settings.
What it never keeps: the prompt text, the note text or the reply text.
"""

import hashlib
import random
import time
from collections.abc import Callable
from dataclasses import dataclass

from meridian_workbench.config import Settings
from meridian_workbench.decorators import count_calls, retry_transient
from meridian_workbench.llm_client import LlmReply, call_model
from meridian_workbench.logs import RunLogger, timed

Caller = Callable[[str, Settings], LlmReply]


@dataclass(frozen=True)
class CallTrace:
    """Enough to find this call again and explain it. Nothing here can hold note text."""

    purpose: str  # "suggest" or "repair"
    input_hash: str  # first 12 hex characters of the prompt's SHA-256
    prompt_version: str
    model: str
    max_tokens: int
    timeout_seconds: float
    attempts: int
    latency_ms: int
    outcome: str  # "OK", or the name of the error class
    input_tokens: int | None
    output_tokens: int | None


def prompt_hash(prompt: str) -> str:
    return hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:12]


def record_trace(
    settings: Settings,
    logger: RunLogger | None,
    prompt: str,
    purpose: str,
    attempts: int,
    outcome: str,
    reply: LlmReply | None,
    latency_ms: int,
) -> CallTrace:
    """Build the trace of one call and write its log line. Shared by the sync and async doors."""
    trace = CallTrace(
        purpose=purpose,
        input_hash=prompt_hash(prompt),
        prompt_version=settings.prompt_version,
        model=settings.model,
        max_tokens=settings.max_tokens,
        timeout_seconds=settings.timeout_seconds,
        attempts=attempts,
        latency_ms=latency_ms,
        outcome=outcome,
        input_tokens=reply.input_tokens if reply else None,
        output_tokens=reply.output_tokens if reply else None,
    )
    if logger:
        logger.log(
            "model_call",
            source="in-" + trace.input_hash,
            status=outcome,
            counts={"attempts": attempts},
            latency_ms=trace.latency_ms,
            usage={"input": reply.input_tokens, "output": reply.output_tokens} if reply else None,
            detail=(
                f"purpose={purpose} prompt={trace.prompt_version} model={trace.model} "
                f"max_tokens={trace.max_tokens} timeout={trace.timeout_seconds:g}s"
            ),
        )
    return trace


class ModelGateway:
    def __init__(
        self,
        settings: Settings,
        caller: Caller = call_model,
        *,
        logger: RunLogger | None = None,
        sleep: Callable[[float], None] = time.sleep,
        rng: random.Random | None = None,
    ) -> None:
        self.settings = settings
        self.caller = caller
        self.logger = logger
        self.sleep = sleep
        self.rng = rng or random.Random()
        self.traces: list[CallTrace] = []

    def call(self, prompt: str, *, purpose: str = "suggest") -> LlmReply:
        """One model call with bounded retries. Bad data and missing keys are never retried."""
        settings = self.settings
        counted = count_calls(lambda: self.caller(prompt, settings))
        guarded = retry_transient(
            max_attempts=settings.retry_max_attempts,
            base=settings.retry_base_seconds,
            cap=settings.retry_cap_seconds,
            rng=self.rng,
            sleep=self.sleep,
        )(counted)

        reply: LlmReply | None = None
        outcome = "OK"
        try:
            with timed() as timing:
                reply = guarded()
        except Exception as error:
            outcome = type(error).__name__  # the class name only: never the message
            raise
        finally:
            # Runs after the timer has closed, on success and on failure alike.
            self._record(prompt, purpose, counted.calls, outcome, reply, timing)
        return reply

    def _record(
        self,
        prompt: str,
        purpose: str,
        attempts: int,
        outcome: str,
        reply: LlmReply | None,
        timing: dict[str, int],
    ) -> None:
        trace = record_trace(
            self.settings,
            self.logger,
            prompt,
            purpose,
            attempts,
            outcome,
            reply,
            timing.get("latency_ms", 0),
        )
        self.traces.append(trace)
