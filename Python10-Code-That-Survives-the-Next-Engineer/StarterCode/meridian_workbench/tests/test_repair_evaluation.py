"""One repair attempt for a formatting failure, and the repeatable evaluation report."""

import json
from collections.abc import Callable

import pytest

from meridian_workbench.ai_client import get_suggestion
from meridian_workbench.config import Settings, load_settings
from meridian_workbench.domain import SourceEvidence, SuggestionStatus
from meridian_workbench.evaluation import eval_set_version, evaluate
from meridian_workbench.golden import load_golden
from meridian_workbench.llm_client import LlmReply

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


def scripted(replies: list[str], prompts: list[str]) -> Callable[[str, Settings], LlmReply]:
    def caller(prompt: str, settings: Settings) -> LlmReply:
        prompts.append(prompt)
        return LlmReply(replies[len(prompts) - 1], "test-model", 100, 20, "end_turn")

    return caller


def test_one_repair_fixes_a_formatting_failure(settings_for: Callable[..., Settings]) -> None:
    prompts: list[str] = []
    caller = scripted(["Sure! Here it is: oops", GOOD], prompts)
    s = get_suggestion("C-1002", NOTE, settings_for(), caller, sleep=lambda x: None)
    assert s.status is SuggestionStatus.OK
    assert len(prompts) == 2 and prompts[1].startswith("Your previous reply")
    assert s.meta is not None and s.meta.detail == "one repair attempt used"
    assert (s.meta.input_tokens, s.meta.output_tokens) == (200, 40)


def test_there_is_never_a_second_repair(settings_for: Callable[..., Settings]) -> None:
    prompts: list[str] = []
    caller = scripted(["nope", "still nope", GOOD], prompts)
    s = get_suggestion("C-1002", NOTE, settings_for(), caller, sleep=lambda x: None)
    assert s.status is SuggestionStatus.INVALID_REPLY
    assert len(prompts) == 2  # the original call and one repair, never a third


def test_wrong_values_are_not_repaired(settings_for: Callable[..., Settings]) -> None:
    prompts: list[str] = []
    bad = GOOD.replace("awaiting address confirmation", "a quote nobody wrote")
    s = get_suggestion(
        "C-1002", NOTE, settings_for(), scripted([bad, GOOD], prompts), sleep=lambda x: None
    )
    assert s.status is SuggestionStatus.INVALID_REPLY
    assert len(prompts) == 1  # asking again would only invite a better-sounding invention


def test_evaluation_keeps_the_four_measures_separate() -> None:
    settings = load_settings()
    path = settings.golden_dir / "golden_set.json"
    report = evaluate(load_golden(path), settings, eval_set_version(path))
    assert report["cases_evaluated"] == 10
    assert (report["structural_validity"]["correct"], report["structural_validity"]["of"]) == (
        9,
        10,
    )
    assert (report["category_correct"]["correct"], report["category_correct"]["of"]) == (7, 7)
    assert (report["grounded"]["correct"], report["grounded"]["of"]) == (7, 7)
    assert (report["abstention_correct"]["correct"], report["abstention_correct"]["of"]) == (9, 10)
    invalid = [r for r in report["rows"] if r["status"] == "INVALID_REPLY"]
    assert [r["golden_id"] for r in invalid] == ["G-09"]  # a quote that is not in the note


def test_evaluation_is_repeatable_and_versioned() -> None:
    settings = load_settings()
    path = settings.golden_dir / "golden_set.json"
    first = evaluate(load_golden(path), settings, eval_set_version(path))
    second = evaluate(load_golden(path), settings, eval_set_version(path))
    assert first == second
    assert first["prompt_version"] == "v2" and first["eval_set_version"].startswith("eval-")


def test_evaluation_names_the_cause_of_each_invalid_reply() -> None:
    settings = load_settings()
    path = settings.golden_dir / "golden_set.json"
    report = evaluate(load_golden(path), settings, eval_set_version(path))
    assert report["invalid_reasons"] == {"quote_not_in_note": 1}
