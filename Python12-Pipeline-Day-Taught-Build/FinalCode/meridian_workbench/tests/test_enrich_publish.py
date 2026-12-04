"""The AI step, the publish gate and the operator view. No Spark, no network, no waiting.

A small finished run is written by hand (pyarrow and a manifest), so these tests start where the
Spark job stops. The model is a fake that answers by note id.
"""

import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from meridian_workbench.batch_model import fault_for, make_caller
from meridian_workbench.config import Settings
from meridian_workbench.domain import SuggestionStatus
from meridian_workbench.enrich import RunNotTrusted, enrich_run, load_trusted_candidates, review_of
from meridian_workbench.llm_client import LlmReply, LlmTimeout
from meridian_workbench.operator_view import (
    find_pipeline_runs,
    load_pipeline_run,
    pipeline_headline,
    shown_rows,
    suggestions_visible,
)
from meridian_workbench.publish import decide, load_gates, publish_run
from meridian_workbench.run_files import TABLES, table_facts, write_json

pytestmark = pytest.mark.unit

MEASURES = ("structural_validity", "grounded", "category_correct", "abstention_correct")


def held_out(share: float = 1.0) -> dict[str, Any]:
    return {m: {"share": share} for m in MEASURES}


NOTES = {
    "N-1": ("ok", "Held at depot awaiting address confirmation"),
    "N-2": ("ok", "Carrier reports a delay at the sorting hub"),
    "N-3": ("abstain", "Customer called again and is very unhappy about the whole thing"),
    "N-4": ("bad_quote", "Parcel arrived damaged and the box was crushed"),
    "N-5": ("timeout", "Out of stock until next week for this item"),
    "N-6": ("not_json", "Customer was not home, card left at the door"),
}


def reply_for(prompt: str, settings: Settings) -> LlmReply:
    if "could not be read as JSON" in prompt:  # the repair question has no note id in it
        return LlmReply("still not json", "m", 50, 3, "end_turn")
    note_id = prompt.split("exactly: ", 1)[1].split("\n", 1)[0]
    kind, text = NOTES[note_id]
    if kind == "timeout":
        raise LlmTimeout("no reply")
    if kind == "not_json":
        return LlmReply("it is probably a delivery issue", "claude-haiku-5-5", 100, 8, "end_turn")
    body: dict[str, Any] = {
        "issue_family": "ADDRESS_CONFIRMATION", "summary": "s", "evidence_span": text[:20],
        "source_note_id": note_id, "review_required": False,
    }  # fmt: skip
    if kind == "bad_quote":
        body["evidence_span"] = "the courier lost the parcel"
    if kind == "abstain":
        body = {"issue_family": None, "summary": None, "evidence_span": None,
                "source_note_id": note_id, "review_required": True, "abstained": True,
                "abstain_reason": "the note does not say what the problem is"}  # fmt: skip
    text_out = json.dumps(body)
    return LlmReply(text_out, "claude-haiku-5-5", 100, len(text_out) // 4, "end_turn")


def build_run(
    root: Path, *, with_manifest: bool = True, keep: tuple[str, ...] = tuple(NOTES)
) -> Path:
    """A finished run: five tables, a quality report and (optionally) its manifest."""
    run = root / "B-test" / "current"
    for name in TABLES:
        (run / name).mkdir(parents=True)
    rows = [
        {"case_id": f"C-{i}", "order_id": f"O-{i}", "source": "cases.csv", "row_number": i + 1,
         "note_id": nid, "note_position": 1, "note_text": text, "note_words": len(text.split()),
         "note_count": 1, "days_overdue": 10 - i, "shipment_status": "IN_TRANSIT",
         "scan_age_days": 2, "shipment_state": "FRESH"}
        for i, (nid, (_, text)) in enumerate(NOTES.items())
        if nid in keep
    ]  # fmt: skip
    pq.write_table(pa.Table.from_pylist(rows), run / "review_candidates" / "part-0.parquet")
    for name, key in [("curated/cases", "case_id"), ("curated/shipments", "order_id")]:
        pq.write_table(pa.Table.from_pylist([{key: "x", "source": "s"}]), run / name / "p.parquet")
    pq.write_table(
        pa.Table.from_pylist([{"source": "notes.json", "position": 1}]),
        run / "curated/notes/p.parquet",
    )
    pq.write_table(
        pa.Table.from_pylist([{"source": "s", "row_number": 1, "category": "MALFORMED"}]),
        run / "quarantine" / "p.parquet",
    )
    write_json(run / "quality_report.json", {
        "batch_id": "B-test", "attempt_id": "A-001", "as_of": "2025-03-10", "outcome": "PASSED",
        "checks": [], "funnel": {"written": 6, "cap": 200},
    })  # fmt: skip
    if with_manifest:
        write_json(run / "manifest.json", {"batch_id": "B-test", "tables": table_facts(run)})
    return run


@pytest.fixture
def ai_settings(settings_for: Callable[..., Settings]) -> Settings:
    return replace(
        settings_for(max_concurrency=4, min_note_words=3, retry_base_seconds=0.0,
                     retry_cap_seconds=0.0, max_calls_per_run=200),
        model="claude-haiku-5-5",
    )  # fmt: skip


# ---- the run must be finished and unchanged ----


def test_an_unfinished_run_is_refused(tmp_path: Path) -> None:
    run = build_run(tmp_path, with_manifest=False)
    with pytest.raises(RunNotTrusted, match="did not finish"):
        load_trusted_candidates(run)


def test_a_table_changed_after_the_job_is_refused(tmp_path: Path) -> None:
    run = build_run(tmp_path)
    pq.write_table(pa.Table.from_pylist([{"case_id": "C-X"}]), run / "curated/cases/p2.parquet")
    with pytest.raises(RunNotTrusted, match="does not match its manifest"):
        load_trusted_candidates(run)


def test_candidates_are_read_oldest_problem_first(tmp_path: Path) -> None:
    run = build_run(tmp_path)
    days = [c["days_overdue"] for c in load_trusted_candidates(run)]
    assert days == sorted(days, reverse=True)


# ---- one question per candidate, bounded, and every outcome has a home ----


def test_every_status_is_kept_and_the_unhappy_ones_go_to_a_person(
    tmp_path: Path, ai_settings: Settings
) -> None:
    run = build_run(tmp_path)
    report = enrich_run(run, ai_settings, reply_for, simulated=True)
    assert report["by_status"] == {"ABSTAINED": 1, "INVALID_REPLY": 2, "OK": 2, "UNAVAILABLE": 1}
    queue = (run / "ai" / "review_queue.csv").read_text(encoding="utf-8").splitlines()
    assert len(queue) == 1 + 4 and report["human_review"] == 4
    assert any("evidence_span does not appear in the note" in line for line in queue)
    assert any("timed out after" in line for line in queue)
    assert not any("N-1," in line or "N-2," in line for line in queue)  # good answers: no queue


def test_suggestions_are_stored_apart_and_the_facts_are_not_touched(
    tmp_path: Path, ai_settings: Settings
) -> None:
    run = build_run(tmp_path)
    before = table_facts(run)
    enrich_run(run, ai_settings, reply_for, simulated=True)
    assert table_facts(run) == before  # the manifest still matches: no fact was edited
    saved = json.loads((run / "ai" / "suggestions.json").read_text())["suggestions"]
    assert {s["case_id"] for s in saved} == {f"C-{i}" for i in range(6)}
    ok = next(s for s in saved if s["status"] == "OK")
    assert ok["evidence_span"] and ok["source_note_id"] and ok["case_source"] == "cases.csv"
    assert ok["review"] == "NONE_NEEDED" and ok["meta"]["input_tokens"] == 100


def test_the_cap_limits_model_calls_and_the_rest_wait_for_a_person(
    tmp_path: Path, ai_settings: Settings
) -> None:
    run = build_run(tmp_path)
    seen: list[str] = []

    def counting(prompt: str, settings: Settings) -> LlmReply:
        seen.append(prompt)
        return reply_for(prompt, settings)

    report = enrich_run(run, replace(ai_settings, max_calls_per_run=2), counting, simulated=True)
    assert report["calls_made"] == 2 and len(seen) == 2
    assert report["skipped_by_cap"] == 4
    saved = json.loads((run / "ai" / "suggestions.json").read_text())["suggestions"]
    assert sum("call cap" in (s["reason"] or "") for s in saved) == 4


def test_a_second_run_reuses_what_worked_and_asks_again_only_about_what_did_not(
    tmp_path: Path, ai_settings: Settings
) -> None:
    run = build_run(tmp_path)
    enrich_run(run, ai_settings, reply_for, simulated=True)
    asked: list[str] = []

    def counting(prompt: str, settings: Settings) -> LlmReply:
        if "exactly: " in prompt:  # a repair question names no note
            asked.append(prompt.split("exactly: ", 1)[1].split("\n", 1)[0])
        return reply_for(prompt, settings)

    second = enrich_run(run, ai_settings, counting, simulated=True)
    assert second["reused_from_cache"] == 3  # N-1, N-2 (OK) and N-3 (abstained) are reused
    assert sorted(set(asked)) == ["N-4", "N-5", "N-6"]


def test_a_note_that_is_too_short_is_not_sent(tmp_path: Path, ai_settings: Settings) -> None:
    run = build_run(tmp_path)
    rows = pq.read_table(run / "review_candidates").to_pylist()
    rows[0]["note_text"] = "see previous"
    result = enrich_run(
        run, ai_settings, reply_for, simulated=True,
        candidates=sorted(rows, key=lambda r: -r["days_overdue"]),
    )  # fmt: skip
    assert result["calls_made"] == 6  # five notes asked, one repair, one note never sent


def test_review_reasons_never_repeat_the_word_reply() -> None:
    why = review_of(SuggestionStatus.INVALID_REPLY, True, "reply: evidence_span is wrong")
    assert why == "invalid reply: evidence_span is wrong"
    assert review_of(SuggestionStatus.OK, False, None) is None


# ---- the stand-in model is deterministic ----


def test_the_stand_in_misbehaves_on_the_same_notes_every_time() -> None:
    first = [fault_for(f"N-{i}-0") for i in range(300)]
    assert first == [fault_for(f"N-{i}-0") for i in range(300)]
    assert 0 < sum(f is not None for f in first) < 30
    assert all(fault_for(f"N-{i}", faults=False) is None for i in range(300))
    assert any(fault_for(f"N-{i}", faults=False, drift=True) for i in range(300))


def test_the_stand_in_quotes_only_what_the_note_says(ai_settings: Settings) -> None:
    caller = make_caller(faults=False, wait=0.0)
    prompt = "x\nsource_note_id exactly: HN-1\nNote: Driver tried twice and nobody was home"
    body = json.loads(caller(prompt, ai_settings).text)
    assert body["issue_family"] == "FAILED_DELIVERY_ATTEMPT"
    assert body["evidence_span"] in "Driver tried twice and nobody was home"


# ---- the publish gate ----


def test_the_gate_publishes_when_every_line_passes(tmp_path: Path, ai_settings: Settings) -> None:
    run = build_run(tmp_path)
    enrich_run(run, ai_settings, reply_for, simulated=True)
    ai = json.loads((run / "ai" / "ai_report.json").read_text())
    ai["review_share"] = 0.1
    good = held_out()
    status, reasons, lines = decide({"outcome": "PASSED"}, ai, good, load_gates())
    assert (status, reasons) == ("PUBLISHED", []) and all(x["ok"] for x in lines)


@pytest.mark.parametrize(
    ("measure", "value"),
    [("grounded", 0.9), ("structural_validity", 0.9), ("category_correct", 0.5),
     ("abstention_correct", 0.7)],
)  # fmt: skip
def test_one_failed_held_out_measure_holds_the_run(measure: str, value: float) -> None:
    held = held_out()
    held[measure] = {"share": value}
    status, reasons, _ = decide(
        {"outcome": "PASSED"}, {"review_share": 0.1, "cost_usd": 0.01}, held, load_gates()
    )
    assert status == "HELD" and len(reasons) == 1 and measure in reasons[0]


def test_a_halted_spark_run_or_a_costly_or_review_heavy_run_is_held() -> None:
    held = held_out()
    ok_ai = {"review_share": 0.1, "cost_usd": 0.01}
    assert decide({"outcome": "HALTED"}, ok_ai, held, load_gates())[0] == "HELD"
    assert (
        decide({"outcome": "PASSED"}, {**ok_ai, "review_share": 0.5}, held, load_gates())[0]
        == "HELD"
    )
    assert (
        decide({"outcome": "PASSED"}, {**ok_ai, "cost_usd": 2.0}, held, load_gates())[0] == "HELD"
    )


def test_the_held_out_set_passes_with_the_stand_in_and_is_held_when_it_drifts(
    tmp_path: Path, ai_settings: Settings
) -> None:
    run = build_run(tmp_path, keep=("N-1", "N-2"))
    enrich_run(run, ai_settings, reply_for, simulated=True)
    good = publish_run(run, ai_settings, make_caller(faults=False, wait=0.0))
    assert good["status"] == "PUBLISHED" and good["suggestions_published"]
    drifted = publish_run(run, ai_settings, make_caller(drift=True, faults=False, wait=0.0))
    assert drifted["status"] == "HELD" and not drifted["suggestions_published"]
    assert drifted["facts_published"] and "structural_validity" in drifted["reasons"][0]


# ---- what the operator sees ----


def test_a_held_run_shows_facts_and_hides_suggestions(
    tmp_path: Path, ai_settings: Settings
) -> None:
    run = build_run(tmp_path, keep=("N-1", "N-2"))
    enrich_run(run, ai_settings, reply_for, simulated=True)
    publish_run(run, ai_settings, make_caller(drift=True, faults=False, wait=0.0))
    view = load_pipeline_run(run)
    assert not suggestions_visible(view)
    row = shown_rows(view)[0]
    assert "days_overdue" in row and "status" not in row and "evidence_span" not in row
    assert pipeline_headline(view)[-1].startswith("Publish: HELD")
    publish_run(run, ai_settings, make_caller(faults=False, wait=0.0))
    assert "status" in shown_rows(load_pipeline_run(run))[0]


def test_the_headline_has_quality_latency_tokens_cost_and_review(
    tmp_path: Path, ai_settings: Settings
) -> None:
    run = build_run(tmp_path / "pipeline", keep=("N-1", "N-2"))
    enrich_run(run, ai_settings, reply_for, simulated=True)
    publish_run(run, ai_settings, make_caller(faults=False, wait=0.0))
    text = "\n".join(pipeline_headline(load_pipeline_run(run)))
    for word in ("SIMULATED", "Latency p50", "tokens", "$", "Review:", "Publish:", "attempt A-001"):
        assert word in text
    assert find_pipeline_runs(tmp_path) == [run]


def test_the_page_shows_a_pipeline_run(
    tmp_path: Path, ai_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    run = build_run(tmp_path / "pipeline", keep=("N-1", "N-2"))
    enrich_run(run, ai_settings, reply_for, simulated=True)
    publish_run(run, ai_settings, make_caller(faults=False, wait=0.0))
    monkeypatch.setenv("MERIDIAN_OUTPUT_DIR", str(tmp_path))
    monkeypatch.setenv("ALLOW_NO_PASSWORD", "1")
    app = AppTest.from_file(
        str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py"), default_timeout=30
    )
    app.run()
    app.sidebar.radio[0].set_value("Pipeline run").run()
    assert not app.exception
    assert any("PUBLISHED" in s.value for s in app.success)
    assert any("Publish: PUBLISHED" in m.value for m in app.markdown)
