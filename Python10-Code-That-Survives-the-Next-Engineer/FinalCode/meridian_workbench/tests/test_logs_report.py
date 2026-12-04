"""Structured logs and the run report: what is recorded, and what must never be."""

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from meridian_workbench.config import Settings
from meridian_workbench.llm_client import LlmReply
from meridian_workbench.logs import RunLogger, read_events, redact, timed
from meridian_workbench.pipeline import run_batch

pytestmark = pytest.mark.contract

SECRET = "sk-live-ABCDEF123456"


def no_call(prompt: str, settings: Settings) -> LlmReply:
    raise AssertionError("recorded mode must not call a model")


def test_redact_masks_key_like_text_and_cuts_length() -> None:
    assert SECRET not in redact(f"call failed with key {SECRET} in header")
    assert "[REDACTED]" in redact("api_key=abc123 was rejected")
    assert len(redact("x" * 500)) == 200


def test_every_event_has_the_same_fields(tmp_path: Path) -> None:
    logger = RunLogger(tmp_path / "run.log.jsonl", "B-test", "A-test")
    logger.log("intake", source="cases.csv", counts={"input": 7}, detail=f"token {SECRET}")
    with timed() as timing:
        pass
    logger.log("suggestion", latency_ms=timing["latency_ms"], usage={"input": 10, "output": 5})
    events = read_events(tmp_path / "run.log.jsonl")
    assert len(events) == 2
    assert {tuple(sorted(e)) for e in events} == {tuple(sorted(events[0]))}
    assert events[0]["batch_id"] == "B-test" and events[0]["attempt_id"] == "A-test"
    assert SECRET not in json.dumps(events)


def test_a_run_log_never_holds_note_text_or_the_key(
    settings_for: Callable[..., Settings], data_dir: Path
) -> None:
    settings = settings_for(ai_mode="recorded", api_key=SECRET)
    run_batch(data_dir, settings, no_call)
    log_text = next(settings.output_dir.glob("batches/*/run.log.jsonl")).read_text("utf-8")
    assert SECRET not in log_text
    assert "awaiting address confirmation" not in log_text
    report_text = next(settings.output_dir.glob("batches/*/run_report.json")).read_text("utf-8")
    assert "awaiting address confirmation" not in report_text


def test_run_report_counts_every_kind_of_case(
    settings_for: Callable[..., Settings], data_dir: Path
) -> None:
    settings = settings_for(ai_mode="recorded")
    summary = run_batch(data_dir, settings, no_call)
    report_path = settings.output_dir / "batches" / summary["batch_id"] / "run_report.json"
    report = json.loads(report_path.read_text("utf-8"))
    assert report["counts"] == {
        "accepted": 7,
        "quarantined": 0,
        "incomplete": 1,
        "suggested": 2,
        "abstained": 1,
        "failed": 0,
    }
    assert report["needs_attention"] == 4
    assert report["freshness"]["status"] == "FRESH"


def test_failed_suggestions_are_counted_as_failed(
    settings_for: Callable[..., Settings], data_dir: Path
) -> None:
    def always_garbage(prompt: str, settings: Settings) -> LlmReply:
        return LlmReply("not json at all", "test-model", 10, 5, "end_turn")

    settings = settings_for()
    summary = run_batch(data_dir, settings, always_garbage)
    report_path = settings.output_dir / "batches" / summary["batch_id"] / "run_report.json"
    counts = json.loads(report_path.read_text("utf-8"))["counts"]
    assert counts["failed"] == 3  # three flagged cases have a note, and all three replies were bad
    assert counts["incomplete"] == 1
    events = read_events(report_path.parent / "run.log.jsonl")
    steps = [e for e in events if e["step"] == "suggestion"]
    assert {e["status"] for e in steps} == {"INVALID_REPLY"}
    assert steps[0]["usage"] == {"input": 20, "output": 10}  # the repair attempt is counted too


def test_the_log_never_holds_a_model_written_abstain_reason(
    settings_for: Callable[..., Settings], data_dir: Path
) -> None:
    settings = settings_for(ai_mode="recorded")
    run_batch(data_dir, settings, no_call)
    log_text = next(settings.output_dir.glob("batches/*/run.log.jsonl")).read_text("utf-8")
    assert "refers to an earlier message" not in log_text  # the recorded N-02 abstain reason
