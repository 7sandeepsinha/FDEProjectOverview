"""Many model questions at once: every answer stays with its own case, and failures stay visible.

The one-after-another path (get_suggestion) is the reference. The concurrent path must give the
same answers for the same notes, however the calls are interleaved.
"""

import asyncio
import json
import random
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from meridian_workbench.ai_client import CAP_REACHED, CallBudget, SuggestionCache, get_suggestion
from meridian_workbench.aio import RateGate
from meridian_workbench.async_ai import (
    DEADLINE_REACHED,
    UNEXPECTED,
    Answer,
    AsyncGateway,
    SuggestRequest,
    suggest_batch,
    suggest_many,
    verify_alignment,
)
from meridian_workbench.config import Settings
from meridian_workbench.demo_model import demo_model
from meridian_workbench.domain import SourceEvidence, SuggestionStatus
from meridian_workbench.eligibility import SKIPPED_SHORT
from meridian_workbench.errors import ReconciliationError
from meridian_workbench.llm_client import LlmRateLimited, LlmReply, LlmServerError, LlmTimeout
from meridian_workbench.make_export import NOTES
from meridian_workbench.simulated import FlakyModel, RateLimitedProvider

pytestmark = pytest.mark.unit

FAST_RETRY = {"retry_base_seconds": 0.001, "retry_cap_seconds": 0.002}


def requests_for(count: int, *, prefix: str = "T") -> list[SuggestRequest]:
    """`count` requests: case C-1000.., note T-0.., and the first five make_export notes in turn."""
    return [
        SuggestRequest(
            f"C-{1000 + i}", SourceEvidence(f"{prefix}-{i}", f"C-{1000 + i}", NOTES[i % 5])
        )
        for i in range(count)
    ]


def run_many(
    requests: list[SuggestRequest],
    settings: Settings,
    acaller: Callable[[str, Settings], object],
    tmp_path: Path,
    budget: CallBudget | None = None,
    **options: object,
) -> list[Answer]:
    cache = SuggestionCache(tmp_path / "cache.json")
    return asyncio.run(
        suggest_many(
            requests,
            settings,
            acaller,  # type: ignore[arg-type]
            cache=cache,
            budget=budget or CallBudget(0),
            **options,  # type: ignore[arg-type]
        )
    )


async def jittered(prompt: str, settings: Settings) -> LlmReply:
    """A model whose calls finish in a random order, so answers come back shuffled."""
    await asyncio.sleep(random.Random(prompt).uniform(0.0, 0.02))
    return demo_model(prompt, settings)


def test_every_answer_stays_with_its_own_case(
    settings_for: Callable[..., Settings], tmp_path: Path
) -> None:
    requests = requests_for(60)
    answers = run_many(requests, settings_for(max_concurrency=8), jittered, tmp_path)
    assert len(answers) == len(requests)  # nothing lost
    assert [a.suggestion.case_id for a in answers] == [r.case_id for r in requests]
    assert [a.suggestion.source_note_id for a in answers] == [r.note.note_id for r in requests]
    assert len({a.suggestion.case_id for a in answers}) == 60  # nothing doubled
    assert all(a.suggestion.status is SuggestionStatus.OK for a in answers)


def test_the_concurrent_path_gives_the_same_answers_as_one_after_another(
    settings_for: Callable[..., Settings], tmp_path: Path
) -> None:
    settings = settings_for(max_concurrency=8, min_note_words=3)
    texts = [*NOTES, "see previous", "ok"]  # two notes are too short to send
    requests = [
        SuggestRequest(f"C-{i}", SourceEvidence(f"T-{i}", f"C-{i}", text))
        for i, text in enumerate(texts * 4)
    ]
    together = run_many(requests, settings, jittered, tmp_path)
    cache = SuggestionCache(tmp_path / "other.json")
    one_by_one = [
        get_suggestion(r.case_id, r.note, settings, caller=demo_model, cache=cache)
        for r in requests
    ]
    assert [a.suggestion for a in together] == one_by_one  # status, family, tokens, everything


def test_only_eligible_notes_reach_the_model(
    settings_for: Callable[..., Settings], tmp_path: Path
) -> None:
    settings = settings_for(max_concurrency=4, min_note_words=3)
    short = SuggestRequest("C-1", SourceEvidence("T-1", "C-1", "see previous"))
    good = SuggestRequest("C-2", SourceEvidence("T-2", "C-2", NOTES[0]))
    asked: list[str] = []

    async def spy(prompt: str, s: Settings) -> LlmReply:
        asked.append(prompt)
        return demo_model(prompt, s)

    answers = run_many([short, good], settings, spy, tmp_path)
    assert len(asked) == 1  # only the long note was sent
    assert answers[0].suggestion.reason == SKIPPED_SHORT
    assert answers[0].suggestion.meta is not None and answers[0].suggestion.meta.mode == "skipped"
    assert answers[1].suggestion.status is SuggestionStatus.OK


def test_a_cached_success_is_reused_and_a_new_one_is_saved(
    settings_for: Callable[..., Settings], tmp_path: Path
) -> None:
    settings = settings_for(max_concurrency=4)
    requests = requests_for(3)
    cache = SuggestionCache(tmp_path / "cache.json")
    calls: list[str] = []

    async def spy(prompt: str, s: Settings) -> LlmReply:
        calls.append(prompt)
        return demo_model(prompt, s)

    first = asyncio.run(suggest_many(requests, settings, spy, cache=cache, budget=CallBudget(0)))
    cache.flush()
    assert len(calls) == 3
    again = SuggestionCache(tmp_path / "cache.json")
    second = asyncio.run(suggest_many(requests, settings, spy, cache=again, budget=CallBudget(0)))
    assert len(calls) == 3  # nothing was asked a second time
    assert all(a.suggestion.meta is not None and a.suggestion.meta.mode == "cached" for a in second)
    assert [a.suggestion.issue_family for a in second] == [a.suggestion.issue_family for a in first]


def test_a_timeout_is_retried_and_the_trace_says_how_many_attempts(
    settings_for: Callable[..., Settings], tmp_path: Path
) -> None:
    settings = settings_for(max_concurrency=2, **FAST_RETRY)
    flaky = FlakyModel({"T-1": [LlmTimeout("slow"), LlmServerError("500")]})
    request = requests_for(3)[1]
    gateway = AsyncGateway(settings, flaky.acall, gate=RateGate(0))
    reply = asyncio.run(gateway.call("exactly: T-1\nNote: " + request.note.text))
    assert reply.finish_reason == "end_turn"
    assert flaky.calls["T-1"] == 3  # two failures, then the answer
    assert [t.attempts for t in gateway.traces] == [3]
    assert gateway.traces[0].outcome == "OK"


def test_a_rate_limited_case_is_unavailable_and_visible_while_the_others_finish(
    settings_for: Callable[..., Settings], tmp_path: Path
) -> None:
    settings = settings_for(max_concurrency=4, **FAST_RETRY)
    always: list[Exception] = [LlmRateLimited("429")] * 3
    flaky = FlakyModel({"T-2": always})
    answers = run_many(requests_for(5), settings, flaky.acall, tmp_path)
    statuses = {a.request.case_id: a.suggestion.status for a in answers}
    assert statuses["C-1002"] is SuggestionStatus.UNAVAILABLE
    assert answers[2].suggestion.reason == "rate limited after 3 attempts"
    assert [s for c, s in statuses.items() if c != "C-1002"] == [SuggestionStatus.OK] * 4


def test_a_slow_call_hits_the_attempt_timeout_and_becomes_unavailable(
    settings_for: Callable[..., Settings], tmp_path: Path
) -> None:
    settings = settings_for(max_concurrency=2, timeout_seconds=0.05, **FAST_RETRY)

    async def stuck(prompt: str, s: Settings) -> LlmReply:
        await asyncio.sleep(5)
        return demo_model(prompt, s)

    answers = run_many(requests_for(1), settings, stuck, tmp_path)
    assert answers[0].suggestion.status is SuggestionStatus.UNAVAILABLE
    assert answers[0].suggestion.reason == "model timed out after 3 attempts"


def test_calls_in_flight_never_pass_the_limit(
    settings_for: Callable[..., Settings], tmp_path: Path
) -> None:
    state = {"now": 0, "peak": 0}

    async def counted(prompt: str, s: Settings) -> LlmReply:
        state["now"] += 1
        state["peak"] = max(state["peak"], state["now"])
        await asyncio.sleep(0.005)
        state["now"] -= 1
        return demo_model(prompt, s)

    run_many(requests_for(40), settings_for(max_concurrency=5), counted, tmp_path)
    assert state["peak"] == 5


def test_a_semaphore_alone_cannot_keep_a_run_under_a_rate_limit(
    settings_for: Callable[..., Settings], tmp_path: Path
) -> None:
    requests = requests_for(30)
    ungated = RateLimitedProvider(limit=20, window=0.5, wait=0.01)
    run_many(requests, settings_for(max_concurrency=8, **FAST_RETRY), ungated.acall, tmp_path)
    assert ungated.rejected > 0  # at most 8 in flight, and still too many starts per second
    gated = RateLimitedProvider(limit=20, window=0.5, wait=0.01)
    settings = settings_for(max_concurrency=8, requests_per_second=30, **FAST_RETRY)
    answers = run_many(requests, settings, gated.acall, tmp_path / "again")
    assert gated.rejected == 0  # the gate spaced out the starts
    assert all(a.suggestion.status is SuggestionStatus.OK for a in answers)


def test_the_cap_is_shared_out_in_case_order(
    settings_for: Callable[..., Settings], tmp_path: Path
) -> None:
    settings = settings_for(max_concurrency=8)
    budget = CallBudget(3)
    answers = run_many(requests_for(6), settings, jittered, tmp_path, budget=budget)
    statuses = [a.suggestion.status for a in answers]
    assert statuses[:3] == [SuggestionStatus.OK] * 3  # the first three cases got the calls
    assert [a.suggestion.reason for a in answers[3:]] == [CAP_REACHED] * 3
    assert budget.used == 3 and budget.skipped_by_cap == 3


def test_an_unexpected_error_in_one_case_is_that_cases_status(
    settings_for: Callable[..., Settings], tmp_path: Path
) -> None:
    async def buggy(prompt: str, s: Settings) -> LlmReply:
        if "exactly: T-1\n" in prompt:
            raise KeyError("a bug in our code")
        return demo_model(prompt, s)

    answers = run_many(requests_for(3), settings_for(max_concurrency=3), buggy, tmp_path)
    assert answers[1].suggestion.status is SuggestionStatus.UNAVAILABLE
    assert answers[1].suggestion.reason == UNEXPECTED + "KeyError"  # the class, never the message
    assert answers[0].suggestion.status is answers[2].suggestion.status is SuggestionStatus.OK


def test_a_deadline_keeps_finished_answers_and_marks_the_rest(
    settings_for: Callable[..., Settings], tmp_path: Path
) -> None:
    async def uneven(prompt: str, s: Settings) -> LlmReply:
        await asyncio.sleep(5 if "exactly: T-2\n" in prompt else 0.0)
        return demo_model(prompt, s)

    answers = run_many(
        requests_for(4), settings_for(max_concurrency=4), uneven, tmp_path, overall_timeout=0.2
    )
    assert answers[2].suggestion.status is SuggestionStatus.UNAVAILABLE
    assert answers[2].suggestion.reason == DEADLINE_REACHED
    assert [answers[i].suggestion.status for i in (0, 1, 3)] == [SuggestionStatus.OK] * 3


def test_a_mixed_up_answer_is_caught_before_it_reaches_a_report() -> None:
    requests = requests_for(2)
    good = Answer(requests[0], get_suggestion_stub(requests[0]), 0)
    swapped = Answer(
        requests[1], get_suggestion_stub(requests[0]), 0
    )  # case 1000's answer, case 1001
    with pytest.raises(ReconciliationError, match="answer 1 is for C-1000"):
        verify_alignment(requests, [good, swapped])
    with pytest.raises(ReconciliationError, match="2 requests but 1 answers"):
        verify_alignment(requests, [good])


def get_suggestion_stub(request: SuggestRequest):  # type: ignore[no-untyped-def]
    from meridian_workbench.ai_client import _status
    from meridian_workbench.domain import CallMetadata

    meta = CallMetadata("live", "m", "v2", 0, 0, "end_turn")
    return _status(request.case_id, request.note, meta, SuggestionStatus.OK, "stub")


def test_suggest_batch_runs_a_blocking_model_on_threads(
    settings_for: Callable[..., Settings], tmp_path: Path
) -> None:
    settings = settings_for(max_concurrency=4)
    requests = requests_for(12)
    cache = SuggestionCache(tmp_path / "cache.json")
    answers = suggest_batch(
        requests, settings, caller=demo_model, acaller=None, cache=cache, budget=CallBudget(0)
    )
    assert [a.suggestion.case_id for a in answers] == [r.case_id for r in requests]
    assert all(a.suggestion.status is SuggestionStatus.OK for a in answers)


@pytest.mark.e2e
def test_a_whole_batch_is_byte_identical_at_one_and_at_eight(
    settings_for: Callable[..., Settings], tmp_path: Path
) -> None:
    from meridian_workbench.make_export import write_export
    from meridian_workbench.pipeline import run_batch

    export = tmp_path / "export"
    write_export(export, 600)
    reports = {}
    for label, in_flight in (("one", 1), ("eight", 8)):
        settings = replace(
            settings_for(max_concurrency=in_flight, min_note_words=3, source_workers=3),
            output_dir=tmp_path / label,
            batch_size=100,
        )
        summary = run_batch(export, settings, demo_model)
        folder = settings.output_dir / "batches" / summary["batch_id"]
        reports[label] = {
            name: (folder / name).read_bytes()
            for name in ("attention_report.json", "quarantine.csv", "cost_report.json")
        }
    assert reports["one"] == reports["eight"]
    suggestions = [
        r["suggestion"]
        for r in json.loads(reports["eight"]["attention_report.json"])
        if r["suggestion"]
    ]
    assert suggestions  # the comparison really covered model answers
