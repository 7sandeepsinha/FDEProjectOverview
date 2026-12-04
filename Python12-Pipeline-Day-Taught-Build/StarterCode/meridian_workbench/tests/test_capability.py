"""Two kinds of evaluation check: a floor that must always hold, and a known gap we are watching."""

from typing import Any

import pytest

from meridian_workbench.config import load_settings
from meridian_workbench.evaluation import eval_set_version, evaluate
from meridian_workbench.golden import load_golden


def recorded_report() -> dict[str, Any]:
    settings = load_settings()
    path = settings.golden_dir / "golden_set.json"
    return evaluate(load_golden(path), settings, eval_set_version(path))


@pytest.mark.regression
def test_the_recorded_scores_do_not_drop_below_the_floor() -> None:
    report = recorded_report()
    floor = {
        "structural_validity": 9,
        "category_correct": 7,
        "grounded": 7,
        "abstention_correct": 9,
    }
    for name, correct in floor.items():
        assert report[name]["correct"] >= correct, f"{name} fell below {correct}"


@pytest.mark.capability
@pytest.mark.xfail(strict=True, reason="known gap: G-09 quotes text that is not in its note")
def test_g09_abstains_instead_of_inventing_a_quote() -> None:
    row = next(r for r in recorded_report()["rows"] if r["golden_id"] == "G-09")
    assert row["abstained"]
