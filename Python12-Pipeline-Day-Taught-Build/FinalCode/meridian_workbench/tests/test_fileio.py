"""File helpers: reading JSON and CSV, and writing so that a failure leaves no mess."""

import json
from pathlib import Path

import pytest

from meridian_workbench.batch import write_json_atomic
from meridian_workbench.fileio import atomic_write, read_csv_dicts, read_json

pytestmark = pytest.mark.unit


def test_read_json_returns_the_parsed_value(tmp_path: Path) -> None:
    path = tmp_path / "a.json"
    path.write_text('{"x": [1, 2]}', encoding="utf-8")
    assert read_json(path) == {"x": [1, 2]}


def test_read_json_passes_a_broken_file_up_unchanged(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        read_json(path)


def test_read_csv_dicts_keys_rows_by_header(tmp_path: Path) -> None:
    path = tmp_path / "a.csv"
    path.write_text("a,b\n1,2\n3\n", encoding="utf-8")
    assert read_csv_dicts(path) == [{"a": "1", "b": "2"}, {"a": "3", "b": None}]


def test_atomic_write_replaces_the_file_when_the_block_succeeds(tmp_path: Path) -> None:
    path = tmp_path / "out.txt"
    with atomic_write(path) as f:
        f.write("new")
    assert path.read_text(encoding="utf-8") == "new"
    assert not (tmp_path / "out.txt.tmp").exists()


def test_atomic_write_keeps_the_old_file_and_removes_the_temp_on_failure(tmp_path: Path) -> None:
    path = tmp_path / "out.txt"
    path.write_text("old", encoding="utf-8")
    with pytest.raises(RuntimeError, match="disk full"):
        with atomic_write(path) as f:
            f.write("half of the new con")
            raise RuntimeError("disk full")
    assert path.read_text(encoding="utf-8") == "old"
    assert not (tmp_path / "out.txt.tmp").exists()


def test_atomic_write_leaves_no_file_at_all_when_the_first_write_fails(tmp_path: Path) -> None:
    path = tmp_path / "fresh.txt"
    with pytest.raises(RuntimeError):
        with atomic_write(path):
            raise RuntimeError("stop")
    assert list(tmp_path.iterdir()) == []


def test_write_json_atomic_with_unwritable_data_leaves_the_old_file(tmp_path: Path) -> None:
    path = tmp_path / "state.json"
    write_json_atomic(path, {"ok": 1})
    with pytest.raises(TypeError):
        write_json_atomic(path, {"bad": object()})
    assert read_json(path) == {"ok": 1}
    assert not (tmp_path / "state.json.tmp").exists()
