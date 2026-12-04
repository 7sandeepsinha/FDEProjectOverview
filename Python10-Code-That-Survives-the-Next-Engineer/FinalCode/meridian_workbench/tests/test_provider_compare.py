"""The provider comparison: measured, simulated and asserted facts kept apart, then judged."""

from collections.abc import Callable
from dataclasses import replace
from typing import Any

import pytest

from meridian_workbench.config import Settings, load_settings
from meridian_workbench.llm_client import CallerClient
from meridian_workbench.ports import LlmReply, LlmRequest, LlmTimeout
from meridian_workbench.provider_compare import (
    Candidate,
    MeteredClient,
    check_requirements,
    compare,
    load_profiles,
    render,
)

pytestmark = pytest.mark.regression


@pytest.fixture(scope="module")
def report() -> dict[str, Any]:
    return compare(load_settings())


def row(report: dict[str, Any], name: str) -> dict[str, Any]:
    found: dict[str, Any] = next(r for r in report["providers"] if r["provider"] == name)
    return found


def test_the_incumbent_scores_what_the_recorded_evaluation_scores(report: dict[str, Any]) -> None:
    m = row(report, "incumbent")["measured"]
    assert [(m[k]["correct"], m[k]["of"]) for k in (
        "structural_validity", "category_correct", "grounded", "abstention_correct")
    ] == [(9, 10), (7, 7), (7, 7), (9, 10)]  # fmt: skip


def test_a_tidy_looking_provider_can_hide_unusable_replies(report: dict[str, Any]) -> None:
    lite = row(report, "northwind-lite")["measured"]
    assert (lite["grounded"]["correct"], lite["grounded"]["of"]) == (5, 5)  # looks perfect
    assert lite["structural_validity"]["correct"] == 7  # three of ten replies were no use
    assert lite["invalid_reasons"] == {"quote_not_in_note": 3}


def test_the_best_quality_can_still_fail_a_requirement_that_is_not_quality(
    report: dict[str, Any],
) -> None:
    pro = row(report, "northwind-pro")
    assert pro["measured"]["abstention_correct"] == {"correct": 10, "of": 10, "share": 1.0}
    assert pro["verdict"] == "FAIL"
    assert pro["failed_requirements"] == [
        "data region is us, we need eu",
        "keeps prompts 30 days, our limit is 0",
    ]


def test_only_one_candidate_passes_and_it_is_the_incumbent(report: dict[str, Any]) -> None:
    assert [r["provider"] for r in report["providers"] if r["verdict"] == "PASS"] == ["incumbent"]


def test_all_candidates_were_asked_the_same_prompt_on_the_same_cases(
    report: dict[str, Any],
) -> None:
    assert report["prompt_version"] == "v2" and len(report["prompt_fingerprint"]) == 12
    assert {r["measured"]["calls"] for r in report["providers"]} == {10}


def test_the_report_has_no_clock_so_the_same_inputs_give_the_same_report(
    report: dict[str, Any],
) -> None:
    assert compare(load_settings()) == report


def test_the_text_table_names_what_is_measured_and_what_is_not(report: dict[str, Any]) -> None:
    text = render(report)
    assert "MEASURED on the golden set" in text
    assert "SIMULATED and ASSERTED (nobody measured these here)" in text
    assert "one case is 10 points" in text


def test_the_incumbent_price_is_not_written_twice() -> None:
    profiles = load_profiles()
    assert "input_per_million_tokens" not in profiles["providers"]["incumbent"]


def test_a_provider_that_never_answers_fails_the_requirements_and_does_not_divide_by_zero(
    settings_for: Callable[..., Settings],
) -> None:
    settings = settings_for()

    def down(prompt: str, s: Settings) -> LlmReply:
        raise LlmTimeout("always down")

    profiles = load_profiles()
    dead = Candidate("incumbent", "claude-haiku-5-5", CallerClient("down", down, settings))
    result = compare(
        replace(settings, retry_base_seconds=0.0, retry_cap_seconds=0.0), [dead], profiles
    )
    only = result["providers"][0]
    assert only["verdict"] == "FAIL"
    assert only["failed_requirements"][0].startswith("structural_validity 0 of 0")


def test_requirements_can_be_checked_on_their_own() -> None:
    good: dict[str, Any] = {
        "measured": {
            "structural_validity": {"correct": 9, "of": 10},
            "grounded": {"correct": 5, "of": 5},
            "abstention_correct": {"correct": 9, "of": 10},
        },
        "asserted": {"data_region": "eu", "retention_days": 0, "training_on_inputs": False},
    }
    assert check_requirements(good, load_profiles()["requirements"]) == []
    bad = {**good, "asserted": {**good["asserted"], "training_on_inputs": True}}
    assert check_requirements(bad, load_profiles()["requirements"]) == [
        "trains on inputs, which we do not allow"
    ]


def test_the_meter_counts_and_changes_nothing_else() -> None:
    class Fixed:
        name = "fixed"

        def complete(self, request: LlmRequest) -> LlmReply:
            return LlmReply("t", request.model, 10, 4, "end_turn")

    meter = MeteredClient(Fixed())
    reply = meter.complete(LlmRequest("p", "m", 1, 1.0))
    assert (reply.text, meter.calls, meter.input_tokens, meter.output_tokens) == ("t", 1, 10, 4)
