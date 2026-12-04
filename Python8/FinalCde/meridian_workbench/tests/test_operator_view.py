"""The operator screen: plain functions first, then the page itself with Streamlit's test runner."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from meridian_workbench.config import PROJECT_ROOT, Settings
from meridian_workbench.llm_client import LlmReply
from meridian_workbench.operator_view import (
    check_password,
    find_batches,
    halt_reason,
    headline,
    hide_raw,
    load_batch,
    pick_output_dir,
)
from meridian_workbench.pipeline import run_batch

pytestmark = pytest.mark.unit


def no_call(prompt: str, settings: Settings) -> LlmReply:
    raise AssertionError("recorded mode must not call a model")


def make_run(settings_for: Callable[..., Settings], data_dir: Path) -> Settings:
    settings = settings_for(ai_mode="recorded")
    run_batch(data_dir, settings, no_call)
    return settings


def test_headline_and_batch_loading(settings_for: Callable[..., Settings], data_dir: Path) -> None:
    settings = make_run(settings_for, data_dir)
    folders = find_batches(settings.output_dir)
    assert len(folders) == 1
    batch = load_batch(folders[0])
    assert batch["report"] is not None
    assert headline(batch["report"]).startswith("7 accepted · 0 quarantined")
    assert [e["step"] for e in batch["events"]][-1] == "report"


def test_raw_rows_are_hidden_unless_asked() -> None:
    rows = [{"source": "cases.csv", "reason": "bad", "raw": "C-1,private text"}]
    assert "raw" not in hide_raw(rows, show_raw=False)[0]
    assert hide_raw(rows, show_raw=True)[0]["raw"] == "C-1,private text"


def test_password_check() -> None:
    assert check_password("open sesame", "open sesame")
    assert not check_password("guess", "open sesame")


def test_password_check_accepts_non_ascii_without_crashing() -> None:
    assert check_password("pass₹word", "pass₹word")
    assert not check_password("pass₹word", "passRword")


def test_sample_output_is_used_when_there_are_no_real_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MERIDIAN_OUTPUT_DIR", raising=False)
    assert pick_output_dir(tmp_path) == tmp_path / "sample_output"
    monkeypatch.setenv("MERIDIAN_OUTPUT_DIR", str(tmp_path / "elsewhere"))
    assert pick_output_dir(tmp_path) == tmp_path / "elsewhere"


def test_halt_reason_comes_from_the_log() -> None:
    events: list[dict[str, Any]] = [
        {"step": "intake", "detail": None},
        {"step": "halt", "detail": "too many rows bad"},
    ]
    assert halt_reason(events) == "too many rows bad"


def test_the_page_renders_a_real_run(
    settings_for: Callable[..., Settings], data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    settings = make_run(settings_for, data_dir)
    monkeypatch.setenv("MERIDIAN_OUTPUT_DIR", str(settings.output_dir))
    monkeypatch.setenv("ALLOW_NO_PASSWORD", "1")  # a local run with no password, on purpose
    app = AppTest.from_file(str(PROJECT_ROOT / "app" / "streamlit_app.py"), default_timeout=20)
    app.run()
    assert not app.exception
    labels = [m.label for m in app.metric]
    assert labels[:3] == ["Accepted", "Quarantined", "Incomplete"]
    assert [m.value for m in app.metric][:2] == ["7", "0"]
    assert json.loads(json.dumps(labels)) == labels


def test_the_page_asks_for_a_password_when_one_is_set(
    settings_for: Callable[..., Settings], data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    settings = make_run(settings_for, data_dir)
    monkeypatch.setenv("MERIDIAN_OUTPUT_DIR", str(settings.output_dir))
    monkeypatch.setenv("APP_PASSWORD", "open sesame")
    app = AppTest.from_file(str(PROJECT_ROOT / "app" / "streamlit_app.py"), default_timeout=20)
    app.run()
    assert len(app.text_input) == 1 and len(app.metric) == 0  # locked: no numbers are shown
    app.text_input[0].set_value("wrong").run()
    assert len(app.metric) == 0
    app.text_input[0].set_value("open sesame").run()
    assert len(app.metric) > 0


def test_the_page_is_closed_when_no_password_is_set(
    settings_for: Callable[..., Settings], data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    settings = make_run(settings_for, data_dir)
    monkeypatch.setenv("MERIDIAN_OUTPUT_DIR", str(settings.output_dir))
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    monkeypatch.delenv("ALLOW_NO_PASSWORD", raising=False)
    app = AppTest.from_file(str(PROJECT_ROOT / "app" / "streamlit_app.py"), default_timeout=20)
    app.run()
    assert len(app.error) == 1 and len(app.metric) == 0  # fail closed: an error, no numbers
