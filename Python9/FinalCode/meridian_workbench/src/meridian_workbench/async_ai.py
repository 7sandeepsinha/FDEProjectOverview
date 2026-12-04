"""Ask the model about many notes at once, under a bound, and keep every answer with its case.

The plan is simple. First, in plain Python and in order, decide for every note whether it needs a
call at all (too short, already cached, over the cap). Then run only the notes that do need a
call, at most `limit` at a time, spaced out by a RateGate. At the end, check that answer n still
belongs to request n. A failure of one case is that case's status; it never stops the others.

get_suggestion (ai_client.py) is untouched. It is the one-after-another path, and the fallback.
"""

import asyncio
import random
import time
from collections.abc import Awaitable, Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import partial

from meridian_workbench.ai_client import (
    CAP_REACHED,
    MODEL_DECLINED,
    CallBudget,
    SuggestionCache,
    _status,
    _unavailable,
    build_prompt,
    build_repair_prompt,
    cache_key,
    interpret_reply,
)
from meridian_workbench.aio import CANCELLED, FAILED, OK, JobOutcome, RateGate, run_bounded
from meridian_workbench.config import Settings
from meridian_workbench.contracts import NOT_JSON
from meridian_workbench.domain import (
    CallMetadata,
    CaseSuggestion,
    SourceEvidence,
    SuggestionStatus,
)
from meridian_workbench.eligibility import skip_reason
from meridian_workbench.errors import ReconciliationError
from meridian_workbench.gateway import Caller, CallTrace, record_trace
from meridian_workbench.llm_client import (
    LlmError,
    LlmRateLimited,
    LlmReply,
    LlmTimeout,
)
from meridian_workbench.logs import RunLogger
from meridian_workbench.retry import RETRYABLE, backoff_delay

AsyncCaller = Callable[[str, Settings], Awaitable[LlmReply]]

UNEXPECTED = "unexpected error: "  # followed by the error's class name, never its message
DEADLINE_REACHED = "not finished: the deadline for this batch passed"


@dataclass(frozen=True)
class SuggestRequest:
    """One question for the model. The case id travels with it from start to finish."""

    case_id: str
    note: SourceEvidence


@dataclass(frozen=True)
class Answer:
    request: SuggestRequest
    suggestion: CaseSuggestion
    latency_ms: int


def threaded(caller: Caller, pool: ThreadPoolExecutor) -> AsyncCaller:
    """Let an ordinary (blocking) model caller be awaited: each call runs on a pool thread."""

    async def run(prompt: str, settings: Settings) -> LlmReply:
        return await asyncio.get_running_loop().run_in_executor(pool, caller, prompt, settings)

    return run


class AsyncGateway:
    """The async door to the model: the same retry rule, trace and log line as ModelGateway.

    Two differences. A wait is an await, so other calls go on while this one waits. And every
    attempt, including a retry, passes the RateGate first, because a retry is a new request.
    """

    def __init__(
        self,
        settings: Settings,
        acaller: AsyncCaller,
        *,
        gate: RateGate,
        logger: RunLogger | None = None,
        rng: random.Random | None = None,
    ) -> None:
        self.settings = settings
        self.acaller = acaller
        self.gate = gate
        self.logger = logger
        self.rng = rng or random.Random()
        self.traces: list[CallTrace] = []

    async def _once(self, prompt: str) -> LlmReply:
        try:
            async with asyncio.timeout(self.settings.timeout_seconds):
                return await self.acaller(prompt, self.settings)
        except TimeoutError as error:  # our clock ran out: say it with our own name
            raise LlmTimeout("no reply within the timeout") from error

    async def call(self, prompt: str, *, purpose: str = "suggest") -> LlmReply:
        s = self.settings
        attempts, outcome = 0, "OK"
        reply: LlmReply | None = None
        start = time.perf_counter()
        try:
            for attempt in range(1, s.retry_max_attempts + 1):
                attempts = attempt
                try:
                    await self.gate.wait()
                    reply = await self._once(prompt)
                    break
                except RETRYABLE as error:
                    if attempt == s.retry_max_attempts:
                        raise
                    delay = backoff_delay(
                        attempt, s.retry_base_seconds, s.retry_cap_seconds, self.rng
                    )
                    print(
                        f"attempt {attempt} failed ({type(error).__name__}); waiting {delay:.2f}s"
                    )
                    await asyncio.sleep(delay)
        except BaseException as error:  # also a cancellation: the trace must not say OK
            outcome = type(error).__name__
            raise
        finally:
            latency_ms = round((time.perf_counter() - start) * 1000)
            trace = record_trace(
                s, self.logger, prompt, purpose, attempts, outcome, reply, latency_ms
            )
            self.traces.append(trace)
        assert reply is not None  # the loop either broke with a reply or raised
        return reply


def plan_request(
    request: SuggestRequest, settings: Settings, cache: SuggestionCache, budget: CallBudget
) -> CaseSuggestion | None:
    """Everything decided in plain Python, before any waiting. None means: this one needs a call.

    The order is the Class 8 order: skip check, then cache, then the cap. It runs one request at a
    time and never awaits, so the cap is shared out in the order of the cases, the same way
    every run. Each request that needs a call takes one place from the cap here.
    """
    case_id, note = request.case_id, request.note
    reason = skip_reason(note, settings.min_note_words)
    if reason:
        meta = CallMetadata("skipped", settings.model, settings.prompt_version, 0, 0, "skipped")
        return _status(case_id, note, meta, SuggestionStatus.ABSTAINED, reason)
    cached = cache.get(cache_key(note, settings))
    if cached is not None:
        meta = CallMetadata(
            "cached",
            settings.model,
            settings.prompt_version,
            0,
            0,
            "cache",
            "reused from an earlier successful run",
        )
        return interpret_reply(cached, case_id, note, meta)
    if not budget.take():
        return _unavailable(case_id, note, settings, CAP_REACHED)
    return None


def _meta_for(settings: Settings, reply: LlmReply, detail: str | None = None) -> CallMetadata:
    return CallMetadata(
        "live",
        reply.model,
        settings.prompt_version,
        reply.input_tokens,
        reply.output_tokens,
        reply.finish_reason,
        detail,
    )


async def ask(
    request: SuggestRequest,
    settings: Settings,
    gateway: AsyncGateway,
    cache: SuggestionCache,
    budget: CallBudget,
) -> CaseSuggestion:
    """One request that already has its place: call, read the reply, repair once, and cache."""
    case_id, note = request.case_id, request.note
    try:
        reply = await gateway.call(build_prompt(note))
    except LlmTimeout:
        reason = f"model timed out after {settings.retry_max_attempts} attempts"
        return _unavailable(case_id, note, settings, reason)
    except LlmRateLimited:
        reason = f"rate limited after {settings.retry_max_attempts} attempts"
        return _unavailable(case_id, note, settings, reason)
    except LlmError as error:
        return _unavailable(case_id, note, settings, str(error))

    if reply.finish_reason == "refusal":
        meta = _meta_for(settings, reply)
        return _status(case_id, note, meta, SuggestionStatus.INVALID_REPLY, MODEL_DECLINED)

    suggestion = interpret_reply(reply.text, case_id, note, _meta_for(settings, reply))
    if suggestion.status is SuggestionStatus.INVALID_REPLY and suggestion.reason == NOT_JSON:
        if not budget.take():  # a repair needs a place too; the first calls already hold theirs
            return suggestion
        try:
            fixed = await gateway.call(build_repair_prompt(reply.text), purpose="repair")
        except LlmError as error:
            return _unavailable(case_id, note, settings, f"repair attempt failed: {error}")
        reply = LlmReply(
            fixed.text,
            fixed.model,
            reply.input_tokens + fixed.input_tokens,
            reply.output_tokens + fixed.output_tokens,
            fixed.finish_reason,
        )
        meta = _meta_for(settings, reply, "one repair attempt used")
        suggestion = interpret_reply(reply.text, case_id, note, meta)
    if suggestion.status in (SuggestionStatus.OK, SuggestionStatus.ABSTAINED):
        cache.put(cache_key(note, settings), reply.text)  # only usable replies are kept
    return suggestion


def verify_alignment(requests: Sequence[SuggestRequest], answers: Sequence[Answer]) -> None:
    """Answer n must belong to request n: same case, same note. Nothing lost, nothing doubled."""
    if len(answers) != len(requests):
        raise ReconciliationError(f"{len(requests)} requests but {len(answers)} answers")
    for position, (request, answer) in enumerate(zip(requests, answers, strict=True)):
        got = answer.suggestion
        if got.case_id != request.case_id or got.source_note_id != request.note.note_id:
            raise ReconciliationError(
                f"answer {position} is for {got.case_id}/{got.source_note_id}, "
                f"but request {position} was {request.case_id}/{request.note.note_id}"
            )


async def suggest_many(
    requests: Sequence[SuggestRequest],
    settings: Settings,
    acaller: AsyncCaller,
    *,
    cache: SuggestionCache,
    budget: CallBudget,
    logger: RunLogger | None = None,
    limit: int | None = None,
    rng: random.Random | None = None,
    overall_timeout: float | None = None,
) -> list[Answer]:
    """One Answer per request, in the order of the requests, whatever order the calls finish in."""
    slots: list[Answer | None] = [None] * len(requests)
    waiting: dict[int, SuggestRequest] = {}
    for position, request in enumerate(requests):
        planned = plan_request(request, settings, cache, budget)
        if planned is None:
            waiting[position] = request
        else:
            slots[position] = Answer(request, planned, 0)

    gateway = AsyncGateway(
        settings, acaller, gate=RateGate(settings.requests_per_second), logger=logger, rng=rng
    )
    jobs = {
        position: partial(ask, request, settings, gateway, cache, budget)
        for position, request in waiting.items()
    }
    outcomes = await run_bounded(
        jobs, limit=limit or settings.max_concurrency, overall_timeout=overall_timeout
    )
    for position, outcome in outcomes.items():
        request = waiting[position]
        slots[position] = Answer(
            request, _suggestion_of(outcome, request, settings), round(outcome.seconds * 1000)
        )

    answers = [slot for slot in slots if slot is not None]
    verify_alignment(requests, answers)
    return answers


def _suggestion_of(
    outcome: JobOutcome[int, CaseSuggestion], request: SuggestRequest, settings: Settings
) -> CaseSuggestion:
    if outcome.status == OK and outcome.value is not None:
        return outcome.value
    if outcome.status == CANCELLED:
        reason = DEADLINE_REACHED
    elif outcome.status == FAILED:
        reason = UNEXPECTED + type(outcome.error).__name__
    else:
        reason = f"{UNEXPECTED}{outcome.status}"
    return _unavailable(request.case_id, request.note, settings, reason)


def suggest_batch(
    requests: Sequence[SuggestRequest],
    settings: Settings,
    *,
    caller: Caller,
    acaller: AsyncCaller | None,
    cache: SuggestionCache,
    budget: CallBudget,
    logger: RunLogger | None = None,
) -> list[Answer]:
    """The door for ordinary (non-async) code: run one batch of requests to the end.

    With no async caller given, the blocking `caller` runs on a pool of `max_concurrency` threads.
    asyncio.run starts a new event loop, so this cannot be called from inside a running loop.
    """
    pool = ThreadPoolExecutor(max_workers=settings.max_concurrency, thread_name_prefix="model")
    try:
        use = acaller or threaded(caller, pool)
        return asyncio.run(
            suggest_many(requests, settings, use, cache=cache, budget=budget, logger=logger)
        )
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
