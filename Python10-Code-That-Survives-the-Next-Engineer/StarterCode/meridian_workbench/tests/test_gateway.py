"""The model gateway: one door for timing, retry, usage and a safe trace."""

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from meridian_workbench.ai_client import get_suggestion
from meridian_workbench.config import Settings
from meridian_workbench.domain import SourceEvidence, SuggestionStatus
from meridian_workbench.gateway import ModelGateway, prompt_hash
from meridian_workbench.llm_client import LlmReply, LlmTimeout, MissingApiKeyError
from meridian_workbench.logs import RunLogger, read_events

pytestmark = pytest.mark.unit

NOTE = SourceEvidence("N-01", "C-1002", "Held at depot awaiting address confirmation")
GOOD = json.dumps(
    {
        "issue_family": "ADDRESS_CONFIRMATION",
        "summary": "Held until the address is confirmed.",
        "evidence_span": "awaiting address confirmation",
        "source_note_id": "N-01",
        "review_required": False,
    }
)


def reply(text: str = "hello") -> LlmReply:
    return LlmReply(text, "test-model", 120, 40, "end_turn")


def test_a_good_call_leaves_a_trace_without_any_text(settings_for: Callable[..., Settings]) -> None:
    gateway = ModelGateway(settings_for(), lambda prompt, s: reply(), sleep=lambda s: None)
    gateway.call("secret note text here")
    (trace,) = gateway.traces
    assert trace.input_hash == prompt_hash("secret note text here")
    assert len(trace.input_hash) == 12
    assert (trace.prompt_version, trace.model) == ("v2", settings_for().model)
    assert (trace.attempts, trace.outcome, trace.purpose) == (1, "OK", "suggest")
    assert (trace.input_tokens, trace.output_tokens) == (120, 40)
    assert "secret note text" not in repr(trace)


def test_the_same_prompt_gives_the_same_hash_and_another_prompt_does_not() -> None:
    assert prompt_hash("abc") == prompt_hash("abc")
    assert prompt_hash("abc") != prompt_hash("abd")


def test_transient_errors_are_retried_and_the_attempts_are_counted(
    settings_for: Callable[..., Settings],
) -> None:
    calls: list[int] = []

    def flaky(prompt: str, settings: Settings) -> LlmReply:
        calls.append(1)
        if len(calls) < 3:
            raise LlmTimeout("slow")
        return reply()

    gateway = ModelGateway(settings_for(), flaky, sleep=lambda s: None)
    gateway.call("p")
    assert gateway.traces[0].attempts == 3 == len(calls)


def test_running_out_of_attempts_raises_and_still_records_the_call(
    settings_for: Callable[..., Settings],
) -> None:
    def slow(prompt: str, settings: Settings) -> LlmReply:
        raise LlmTimeout("slow")

    gateway = ModelGateway(settings_for(), slow, sleep=lambda s: None)
    with pytest.raises(LlmTimeout):
        gateway.call("p")
    trace = gateway.traces[0]
    assert (trace.outcome, trace.attempts) == ("LlmTimeout", 3)
    assert trace.input_tokens is None and trace.output_tokens is None


def test_a_missing_key_is_tried_once(settings_for: Callable[..., Settings]) -> None:
    def no_key(prompt: str, settings: Settings) -> LlmReply:
        raise MissingApiKeyError("MERIDIAN_LLM_API_KEY is not set")

    gateway = ModelGateway(settings_for(), no_key, sleep=lambda s: None)
    with pytest.raises(MissingApiKeyError):
        gateway.call("p")
    assert gateway.traces[0].attempts == 1


def test_a_bug_in_the_caller_is_recorded_by_class_name_and_not_swallowed(
    settings_for: Callable[..., Settings],
) -> None:
    def buggy(prompt: str, settings: Settings) -> LlmReply:
        raise KeyError("oops")

    gateway = ModelGateway(settings_for(), buggy, sleep=lambda s: None)
    with pytest.raises(KeyError):
        gateway.call("p")
    assert (gateway.traces[0].outcome, gateway.traces[0].attempts) == ("KeyError", 1)


def test_the_log_line_has_the_usual_ten_keys_and_no_text_or_key(
    tmp_path: Path, settings_for: Callable[..., Settings]
) -> None:
    logger = RunLogger(tmp_path / "run.log.jsonl", "B-test", "A-test")
    settings = settings_for()
    gateway = ModelGateway(settings, lambda prompt, s: reply(), logger=logger)
    gateway.call("Note says: awaiting address confirmation")
    text = (tmp_path / "run.log.jsonl").read_text(encoding="utf-8")
    (event,) = read_events(tmp_path / "run.log.jsonl")
    assert len(event) == 10 and event["step"] == "model_call" and event["status"] == "OK"
    assert event["counts"] == {"attempts": 1} and event["usage"] == {"input": 120, "output": 40}
    assert event["latency_ms"] >= 0
    assert "prompt=v2" in event["detail"] and f"model={settings.model}" in event["detail"]
    assert event["source"] == "in-" + prompt_hash("Note says: awaiting address confirmation")
    assert "awaiting address" not in text and "test-key-not-real" not in text


def test_get_suggestion_logs_a_repair_call_as_its_own_line(
    tmp_path: Path, settings_for: Callable[..., Settings]
) -> None:
    answers = iter(['{"issue_family": "ADDRESS_CONF', GOOD])

    def caller(prompt: str, settings: Settings) -> LlmReply:
        return reply(next(answers))

    logger = RunLogger(tmp_path / "run.log.jsonl", "B-test", "A-test")
    suggestion = get_suggestion(
        "C-1002", NOTE, settings_for(), caller, sleep=lambda s: None, logger=logger
    )
    assert suggestion.status is SuggestionStatus.OK
    events = read_events(tmp_path / "run.log.jsonl")
    assert [e["step"] for e in events] == ["model_call", "model_call"]
    assert ["purpose=suggest" in events[0]["detail"], "purpose=repair" in events[1]["detail"]] == [
        True,
        True,
    ]
