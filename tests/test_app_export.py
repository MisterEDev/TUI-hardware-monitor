"""Pilot tests for explicit snapshot export and status feedback."""

from __future__ import annotations

import asyncio
import csv
from pathlib import Path

import pytest

from hw_tui import app as app_module
from hw_tui.app import HardwareMonitorApp
from hw_tui.exporter import ExportError, write_export_file as real_write_export_file
from hw_tui.models import CoreSample, GpuSample, HardwareSnapshot

SNAPSHOT = HardwareSnapshot(
    platform_label="Windows",
    cores=[
        CoreSample(core=0, load_pct=12.5, freq_mhz=3200.0),
        CoreSample(core=1, load_pct=50.0, freq_mhz=None),
    ],
    gpus=[
        GpuSample(
            name="Test GPU",
            load_pct=42.0,
            mem_used_mb=1024.0,
            mem_total_mb=8192.0,
            temp_c=65.0,
        )
    ],
)


def _mock_collector(monkeypatch) -> None:
    monkeypatch.setattr(app_module, "prime_cpu_counter", lambda: None)
    monkeypatch.setattr(app_module, "collect_snapshot", lambda: SNAPSHOT)


def test_export_only_runs_on_keypress_and_reports_saved_path(
    tmp_path, monkeypatch
) -> None:
    _mock_collector(monkeypatch)
    calls: list[tuple[Path, HardwareSnapshot]] = []

    def fake_write(path, snapshot, format=None):
        calls.append((Path(path), snapshot))
        return real_write_export_file(path, snapshot, format)

    monkeypatch.setattr(app_module, "write_export_file", fake_write)
    export_dir = tmp_path / "exports"

    async def run() -> None:
        app = HardwareMonitorApp(export_dir=export_dir)
        async with app.run_test() as pilot:
            await pilot.pause(0.3)
            assert calls == []
            assert not export_dir.exists() or list(export_dir.glob("*")) == []

            await pilot.press("e")
            await app.workers.wait_for_complete()
            await pilot.pause()

            assert len(calls) == 1
            saved_path, exported_snapshot = calls[0]
            assert saved_path.parent == export_dir
            assert saved_path.name.startswith("hw-snapshot-")
            assert saved_path.suffix == ".csv"
            assert exported_snapshot == SNAPSHOT
            assert saved_path.exists()

            with saved_path.open(encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            assert len(rows) == 3
            assert rows[0]["record_type"] == "cpu"
            assert rows[2]["gpu_name"] == "Test GPU"

            status = app.query_one("#status_bar")
            status_text = str(status.render())
            assert "Saved snapshot to" in status_text
            assert str(saved_path) in status_text
            assert status.has_class("state-success")
            assert not status.has_class("state-error")

    asyncio.run(run())


def test_export_failure_is_reported_and_app_stays_responsive(
    tmp_path, monkeypatch
) -> None:
    _mock_collector(monkeypatch)

    def fake_write(path, snapshot, format=None):
        raise ExportError("disk full", path=Path(path))

    monkeypatch.setattr(app_module, "write_export_file", fake_write)
    export_dir = tmp_path / "exports"

    async def run() -> None:
        app = HardwareMonitorApp(export_dir=export_dir)
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("e")
            await app.workers.wait_for_complete()
            await pilot.pause()

            status = app.query_one("#status_bar")
            status_text = str(status.render())
            assert "Export failed:" in status_text
            assert "disk full" in status_text
            assert status.has_class("state-error")
            assert not status.has_class("state-success")
            assert app.is_running
            assert list(export_dir.glob("*")) == []

            # The app still handles input and quits cleanly after an error.
            await pilot.press("p")
            assert app.paused is True
            await pilot.press("q")
            await pilot.pause()
            assert not app.is_running

    asyncio.run(run())


@pytest.mark.parametrize("error", [OSError("permission denied"), ExportError("bad path")])
def test_export_handles_unexpected_and_structured_errors(
    tmp_path, monkeypatch, error
) -> None:
    _mock_collector(monkeypatch)

    def fake_write(path, snapshot, format=None):
        raise error

    monkeypatch.setattr(app_module, "write_export_file", fake_write)

    async def run() -> None:
        app = HardwareMonitorApp(export_dir=tmp_path)
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("e")
            await app.workers.wait_for_complete()
            await pilot.pause()

            status = app.query_one("#status_bar")
            status_text = str(status.render())
            assert "Export failed:" in status_text
            assert str(error) in status_text
            assert status.has_class("state-error")
            assert app.is_running

    asyncio.run(run())
