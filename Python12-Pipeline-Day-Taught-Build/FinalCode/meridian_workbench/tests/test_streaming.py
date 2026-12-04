"""Streaming helpers: same answers as the list versions, with one item in hand at a time."""

import json
from collections.abc import Callable
from itertools import islice
from pathlib import Path
from typing import Any

import pytest

from meridian_workbench.domain import Ledger
from meridian_workbench.fileio import iter_csv_dicts, read_csv_dicts, write_json_array
from meridian_workbench.loaders import flat, iter_cases, load_cases
from meridian_workbench.reconcile import apply_duplicate_policy, iter_unique_cases
from meridian_workbench.streams import batched

pytestmark = pytest.mark.unit


def test_iter_csv_dicts_gives_the_same_rows_as_read_csv_dicts(tmp_path: Path) -> None:
    path = tmp_path / "a.csv"
    path.write_text("a,b\n1,2\n3\n", encoding="utf-8")
    assert list(iter_csv_dicts(path)) == read_csv_dicts(path)


def test_iter_cases_is_lazy(cases_file: Callable[..., Path]) -> None:
    path = cases_file(
        "C-1001,O-5001,SHIPPED,2025-03-01", "C-1002,O-5002,SHIPPED,2025-03-02", "bad,row,here,now"
    )
    ledger = Ledger("cases.csv")
    first = list(islice(iter_cases(path, ledger), 1))
    assert len(first) == 1
    assert ledger.input_rows == 1  # the other rows have not been read yet


@pytest.mark.parametrize("count", [0, 1, 2, 7])
def test_write_json_array_matches_json_dumps_byte_for_byte(tmp_path: Path, count: int) -> None:
    items: list[dict[str, Any]] = [
        {"b": i, "a": {"z": [1, 2], "y": None}, "text": 'quote " and \n newline'}
        for i in range(count)
    ]
    path = tmp_path / "out.json"
    assert write_json_array(path, iter(items)) == count
    assert path.read_text("utf-8") == json.dumps(items, indent=2, sort_keys=True)


def test_write_json_array_with_a_failing_stream_leaves_the_old_file(tmp_path: Path) -> None:
    path = tmp_path / "out.json"
    path.write_text("old", encoding="utf-8")

    def broken() -> Any:
        yield {"ok": 1}
        raise RuntimeError("stopped half way")

    with pytest.raises(RuntimeError):
        write_json_array(path, broken())
    assert path.read_text("utf-8") == "old"
    assert [p.name for p in tmp_path.iterdir()] == ["out.json"]  # no .tmp file left


def test_batched_makes_short_last_batch_and_rejects_bad_size() -> None:
    assert list(batched(range(5), 2)) == [[0, 1], [2, 3], [4]]
    assert list(batched([], 3)) == []
    with pytest.raises(ValueError):
        list(batched(range(3), 0))


def test_iter_unique_cases_matches_apply_duplicate_policy(cases_file: Callable[..., Path]) -> None:
    path = cases_file(
        "C-1001,O-5001,SHIPPED,2025-03-01",
        "C-1001,O-5002,SHIPPED,2025-03-02",
        "C-1003,O-5003,SHIPPED,not-a-date",
        "C-1004,O-5004,SHIPPED,2025-03-04",
    )
    rows, list_ledger = load_cases(path)
    kept = apply_duplicate_policy(rows, list_ledger, "first_wins")

    stream_ledger = Ledger("cases.csv")
    streamed = list(iter_unique_cases(iter_cases(path, stream_ledger), stream_ledger, "first_wins"))

    assert streamed == kept
    assert stream_ledger.accepted == list_ledger.accepted == 2
    assert stream_ledger.rejected == list_ledger.rejected  # same rows, same order


def test_iter_unique_cases_checks_the_policy_at_once() -> None:
    with pytest.raises(ValueError):
        iter_unique_cases([], Ledger("cases.csv"), "nonsense")  # no need to start the loop


def test_flat_matches_the_values_asdict_would_give(cases_file: Callable[..., Path]) -> None:
    from dataclasses import asdict

    rows, _ = load_cases(cases_file("C-1001,O-5001,SHIPPED,2025-03-01"))
    assert flat(rows[0][1]) == asdict(rows[0][1])
