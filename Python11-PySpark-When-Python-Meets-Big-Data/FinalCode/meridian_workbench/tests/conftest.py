"""Shared helpers: temporary settings, a private copy of the data, and a closed network."""

import shutil
import socket
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from pyspark.sql import SparkSession

from meridian_workbench.config import Settings, load_settings

LOOPBACK = {"127.0.0.1", "::1", "localhost"}


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Routine tests never reach the network. A test that tries fails at once, and says why.

    This machine talking to itself is allowed: Spark's Python side reaches its own JVM through a
    socket on 127.0.0.1. Any other address is refused.
    """
    real_connect = socket.socket.connect

    def guarded(self: socket.socket, address: Any, *args: Any, **kwargs: Any) -> Any:
        host = address[0] if isinstance(address, tuple) else address
        if host in LOOPBACK:
            return real_connect(self, address, *args, **kwargs)
        raise RuntimeError("network access is blocked in routine tests; use a fake model")

    monkeypatch.setattr(socket.socket, "connect", guarded)


@pytest.fixture(scope="session")
def spark() -> Iterator[SparkSession]:
    """One SparkSession for the whole test run. Starting Spark takes seconds; sharing it is cheap.

    Skipped, with a reason, when pyspark or a Java runtime is not installed.
    """
    pytest.importorskip("pyspark")
    if shutil.which("java") is None:
        pytest.skip("Spark needs a Java runtime (17 or newer) on the PATH")
    from meridian_workbench.spark.session import build_session

    session = build_session("meridian-tests")
    yield session
    session.stop()


@pytest.fixture
def settings_for(tmp_path: Path) -> Callable[..., Settings]:
    """Settings that write outputs under tmp_path, run in live mode, and carry a fake key.

    The cost controls (call cap, short-note skip) and the concurrency controls (calls in flight,
    calls per second) start switched off, so older tests keep their meaning. A test of a control
    turns it on by name: settings_for(max_calls_per_run=3) or settings_for(max_concurrency=4).
    """

    def make(**changes: Any) -> Settings:
        base = replace(
            load_settings(),
            output_dir=tmp_path / "outputs",
            ai_mode="live",
            api_key="test-key-not-real",
            max_calls_per_run=0,
            min_note_words=0,
            max_concurrency=1,
            requests_per_second=0.0,
            source_workers=1,
        )
        return replace(base, **changes)

    return make


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    """A private copy of the real data files, so a test can never change the originals."""
    target = tmp_path / "data"
    shutil.copytree(load_settings().data_dir, target)
    return target


@pytest.fixture
def cases_file(tmp_path: Path) -> Callable[..., Path]:
    """Write a small cases.csv under tmp_path from the rows you give it."""

    def make(*rows: str) -> Path:
        path = tmp_path / "cases.csv"
        path.write_text(
            "case_id,order_id,order_status,promised_date\n" + "\n".join(rows) + "\n",
            encoding="utf-8",
        )
        return path

    return make
