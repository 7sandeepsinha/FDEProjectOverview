"""Ports and adapters: the same application on files and on fakes, with the same answers.

The application core (run_batch_with) is given its sources, its store and its model. These checks
run it on the file adapters and on the memory adapters and compare what comes out.
"""

import builtins
import io
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from fakes import GOOD, reply, scripted
from meridian_workbench.config import Settings
from meridian_workbench.errors import MissingSource, UnreadableSource
from meridian_workbench.file_adapters import (
    FolderStore,
    JsonListFileSource,
    folder_sources,
)
from meridian_workbench.memory_adapters import (
    MemoryRecordSource,
    MemoryStore,
    MissingMemorySource,
    memory_sources,
)
from meridian_workbench.pipeline import run_batch, run_batch_with
from meridian_workbench.ports import BatchStore, SourceSet

pytestmark = pytest.mark.unit

NAMES = ("cases", "notes", "shipments", "inventory")


def _without_attempt(document: dict[str, Any]) -> dict[str, Any]:
    """Every attempt has its own ID, so two honest runs never share it."""
    return {k: v for k, v in document.items() if k != "attempt_id"}


def _quiet_caller() -> Any:
    caller, _ = scripted(reply(GOOD))
    return caller


# ---- the source port: files and memory keep the same promise ----


def test_a_memory_copy_gives_the_same_records_names_and_identity(data_dir: Path) -> None:
    files = folder_sources(data_dir)
    copy = memory_sources(files)
    for name in NAMES:
        real, fake = getattr(files, name), getattr(copy, name)
        assert fake.name == real.name
        assert list(fake.records()) == list(real.records())
        assert fake.identity() == real.identity()


def test_a_source_changes_its_identity_when_its_content_changes(data_dir: Path) -> None:
    before = folder_sources(data_dir).cases.identity()
    with open(data_dir / "cases.csv", "a", encoding="utf-8") as f:
        f.write("C-1999,O-5999,SHIPPED,2025-03-01\n")
    assert folder_sources(data_dir).cases.identity() != before


def test_literal_records_get_an_identity_from_their_content() -> None:
    one = MemoryRecordSource("notes.json", [{"note_id": "N-1"}])
    two = MemoryRecordSource("notes.json", [{"note_id": "N-2"}])
    assert one.identity() != two.identity()
    assert one.identity() == MemoryRecordSource("notes.json", [{"note_id": "N-1"}]).identity()


def test_an_unreadable_json_source_raises_the_same_error_as_before(tmp_path: Path) -> None:
    bad = tmp_path / "notes.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(UnreadableSource, match="notes.json is not valid JSON"):
        list(JsonListFileSource(bad).records())
    bad.write_text('{"a": 1}', encoding="utf-8")
    with pytest.raises(UnreadableSource, match="must hold a list of notes"):
        list(JsonListFileSource(bad).records())


def test_every_missing_source_is_named_at_once_on_any_adapter(
    settings_for: Callable[..., Settings], data_dir: Path
) -> None:
    files = folder_sources(data_dir)
    gone = SourceSet(
        cases=files.cases,
        notes=MissingMemorySource("notes.json"),
        shipments=MissingMemorySource("shipments.csv"),
        inventory=files.inventory,
        where="memory",
    )
    with pytest.raises(MissingSource, match=r"memory: notes.json, shipments.csv"):
        run_batch_with(gone, lambda batch_id: MemoryStore(), settings_for(), _quiet_caller())


# ---- the whole application: same answers on files and on fakes ----


def test_the_same_batch_on_files_and_on_memory_gives_the_same_everything(
    settings_for: Callable[..., Settings], data_dir: Path, tmp_path: Path
) -> None:
    settings = settings_for()
    caller = _quiet_caller()
    on_files = run_batch(data_dir, settings, caller)

    store = MemoryStore()
    # A different output folder, because the suggestion cache still lives there (a file).
    elsewhere = settings_for(output_dir=tmp_path / "elsewhere")
    on_memory = run_batch_with(
        memory_sources(folder_sources(data_dir)), lambda batch_id: store, elsewhere, caller
    )

    assert on_memory["batch_id"] == on_files["batch_id"]
    assert _without_attempt(on_memory) == _without_attempt(on_files)
    folder = settings.output_dir / "batches" / on_files["batch_id"]
    assert store.results == json.loads((folder / "attention_report.json").read_text("utf-8"))
    for name in ("run_report.json", "cost_report.json", "summary.json"):
        on_disk = json.loads((folder / name).read_text("utf-8"))
        assert _without_attempt(store.documents[name]) == _without_attempt(on_disk)
    assert store.quarantine == []
    assert (folder / "quarantine.csv").read_text("utf-8").count("\n") == 1  # header only


def test_a_run_on_literal_records_opens_only_two_files_and_they_are_not_sources(
    settings_for: Callable[..., Settings], monkeypatch: pytest.MonkeyPatch
) -> None:
    sources = SourceSet(
        cases=MemoryRecordSource(
            "cases.csv",
            [
                {
                    "case_id": "C-1001",
                    "order_id": "O-5001",
                    "order_status": "SHIPPED",
                    "promised_date": "2025-03-01",
                }
            ],
            first_position=2,
        ),
        notes=MemoryRecordSource(
            "notes.json",
            [
                {
                    "note_id": "N-01",
                    "case_id": "C-1001",
                    "text": "Held at depot awaiting address confirmation",
                }
            ],
        ),
        shipments=MemoryRecordSource(
            "shipments.csv",
            [
                {
                    "order_id": "O-5001",
                    "carrier": "NorthPost",
                    "shipment_status": "HELD",
                    "last_scan_date": "2025-03-09",
                }
            ],
            first_position=2,
        ),
        inventory=MemoryRecordSource(
            "inventory.csv",
            [{"order_id": "O-5001", "sku": "SKU-100", "units_on_hand": "4", "unit_value": "9.50"}],
            first_position=2,
        ),
        where="memory",
    )
    opened: list[str] = []
    real_open = builtins.open
    real_io_open = io.open

    def spy(real: Callable[..., Any]) -> Callable[..., Any]:
        def wrapper(file: Any, *args: Any, **kwargs: Any) -> Any:
            opened.append(Path(str(file)).name)
            return real(file, *args, **kwargs)

        return wrapper

    settings = settings_for()  # reads settings.toml, so build it before the spy starts
    monkeypatch.setattr(builtins, "open", spy(real_open))
    monkeypatch.setattr(io, "open", spy(real_io_open))
    store = MemoryStore()
    summary = run_batch_with(sources, lambda batch_id: store, settings, _quiet_caller())
    assert [f["case_id"] for f in summary["flagged"]] == ["C-1001"]
    assert store.results[0]["suggestion"]["status"] == "OK"
    # Two file touches are left, and they are the next two boundaries: the price table is read
    # from config/prices.toml, and the suggestion cache is saved as a file.
    assert set(opened) == {"prices.toml", "suggestion_cache.json.tmp"}


def test_a_rerun_on_a_memory_store_reuses_the_finished_batch(
    settings_for: Callable[..., Settings], data_dir: Path
) -> None:
    caller, prompts = scripted(reply(GOOD))
    sources = memory_sources(folder_sources(data_dir))
    store = MemoryStore()
    first = run_batch_with(sources, lambda batch_id: store, settings_for(), caller)
    calls = len(prompts)
    second = run_batch_with(sources, lambda batch_id: store, settings_for(), caller)
    assert len(prompts) == calls and calls == 3
    assert second == first
    assert [outcome for _, outcome in store.attempts][-1].startswith("reused")


def test_a_halted_run_says_so_on_any_store(
    settings_for: Callable[..., Settings], data_dir: Path
) -> None:
    (data_dir / "shipments.csv").write_text(
        "order_id,carrier,shipment_status,last_scan_date\nO-5001,x,y,not-a-date\n"
        "O-5002,x,y,not-a-date\n",
        encoding="utf-8",
    )
    store = MemoryStore()
    from meridian_workbench.errors import QualityGateFailed

    with pytest.raises(QualityGateFailed):
        run_batch_with(
            memory_sources(folder_sources(data_dir)),
            lambda batch_id: store,
            settings_for(),
            _quiet_caller(),
        )
    assert store.attempts[-1][1].startswith("halted:")
    assert store.documents.get("summary.json") is None  # no finished marker
    assert len(store.quarantine) >= 2  # the quarantine was written before the gate halted


# ---- the sink port: the folder store keeps the same promises ----


def test_a_folder_store_writes_a_report_that_is_never_half_written(tmp_path: Path) -> None:
    store: BatchStore = FolderStore(tmp_path / "batch")

    def results() -> Any:
        yield {"case_id": "C-1"}
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        store.write_results(results())
    assert not (tmp_path / "batch" / "attention_report.json").exists()
    assert store.write_results(iter([{"case_id": "C-1"}])) == 1
    assert store.read_document("summary.json") is None
    store.write_document("summary.json", {"done": True})
    assert store.read_document("summary.json") == {"done": True}
