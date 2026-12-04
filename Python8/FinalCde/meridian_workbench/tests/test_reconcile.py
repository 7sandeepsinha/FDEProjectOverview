"""The books balance, the gate holds at its edge, and the same input gives the same files."""

from collections.abc import Callable
from pathlib import Path

import pytest

from fakes import GOOD, reply, scripted
from meridian_workbench.config import Settings
from meridian_workbench.domain import Ledger, RejectCategory
from meridian_workbench.errors import QualityGateFailed, ReconciliationError
from meridian_workbench.pipeline import run_batch
from meridian_workbench.reconcile import check_quality, reconcile

pytestmark = pytest.mark.unit


def books(rows: int, accepted: int, rejected: int) -> Ledger:
    ledger = Ledger("cases.csv", input_rows=rows, accepted=accepted)
    for n in range(rejected):
        ledger.reject(n + 2, RejectCategory.MALFORMED, "raw row", "a reason")
    return ledger


@pytest.mark.parametrize(("rows", "accepted", "rejected"), [(0, 0, 0), (5, 5, 0), (5, 3, 2)])
def test_balanced_books_pass(rows: int, accepted: int, rejected: int) -> None:
    reconcile(books(rows, accepted, rejected))


@pytest.mark.parametrize(
    ("rows", "accepted", "rejected", "difference"), [(5, 3, 1, 1), (5, 5, 1, -1), (5, 0, 0, 5)]
)
def test_unbalanced_books_name_the_difference(
    rows: int, accepted: int, rejected: int, difference: int
) -> None:
    with pytest.raises(ReconciliationError, match=f"difference of {difference}"):
        reconcile(books(rows, accepted, rejected))


@pytest.mark.parametrize(
    ("rows", "rejected", "halts"), [(20, 0, False), (20, 1, False), (20, 2, True), (0, 0, True)]
)
def test_the_quality_gate_holds_at_exactly_five_percent(
    rows: int, rejected: int, halts: bool
) -> None:
    ledger = books(rows, rows - rejected, rejected)
    if halts:
        with pytest.raises(QualityGateFailed):
            check_quality(ledger, 0.05)
    else:
        check_quality(ledger, 0.05)  # 1 of 20 is exactly 5 percent, and that passes


@pytest.mark.e2e
def test_the_same_input_gives_the_same_files(
    settings_for: Callable[..., Settings], data_dir: Path, tmp_path: Path
) -> None:
    caller, _ = scripted(reply(GOOD))
    first = settings_for(output_dir=tmp_path / "run_a")
    second = settings_for(output_dir=tmp_path / "run_b")
    run_batch(data_dir, first, caller=caller)
    run_batch(data_dir, second, caller=caller)
    (folder_a,) = (first.output_dir / "batches").iterdir()
    (folder_b,) = (second.output_dir / "batches").iterdir()
    assert folder_a.name == folder_b.name  # the batch ID depends only on the inputs and the rules
    for name in ("attention_report.json", "quarantine.csv"):
        assert (folder_a / name).read_bytes() == (folder_b / name).read_bytes()
