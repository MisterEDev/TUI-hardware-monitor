"""Textual pilot tests for the hardware monitor app using mocked collectors."""

from __future__ import annotations

import asyncio

from hw_tui import app as app_module
from hw_tui.app import HardwareMonitorApp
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


def _install_mocks(monkeypatch) -> dict[str, int]:
    calls = {"prime": 0, "snapshot": 0}

    def fake_prime() -> None:
        calls["prime"] += 1

    def fake_collect() -> HardwareSnapshot:
        calls["snapshot"] += 1
        return SNAPSHOT

    monkeypatch.setattr(app_module, "prime_cpu_counter", fake_prime)
    monkeypatch.setattr(app_module, "collect_snapshot", fake_collect)
    return calls


def test_initial_render(monkeypatch) -> None:
    calls = _install_mocks(monkeypatch)

    async def run() -> None:
        app = HardwareMonitorApp()
        async with app.run_test() as pilot:
            await pilot.pause()
            table = app.query_one("#cpu_table")
            gpu_panel = app.query_one("#gpu_panel")

            assert calls == {"prime": 1, "snapshot": 1}
            assert len(table.columns) == 4
            assert table.row_count == 2
            assert table.get_row_at(0) == [
                "0",
                "12.5%",
                "█░░░░░",
                "3200 MHz",
            ]
            assert table.get_row_at(1) == [
                "1",
                "50.0%",
                "███░░░",
                "N/A",
            ]
            gpu_text = str(gpu_panel.render())
            assert "Test GPU" in gpu_text
            assert "42.0%" in gpu_text
            assert "Trend:" in gpu_text
            assert "Temp trend:" in gpu_text
            assert "▄" in gpu_text
            assert "▆" in gpu_text
            assert "1024 / 8192 MB" in gpu_text
            assert "65.0°C" in gpu_text
            assert "LIVE" in app.sub_title
            assert "1.00s" in app.sub_title
            assert table.has_class("state-success")
            assert gpu_panel.has_class("state-accent")

    asyncio.run(run())


def test_pause_toggle_stops_snapshot_calls(monkeypatch) -> None:
    calls = _install_mocks(monkeypatch)

    async def run() -> None:
        app = HardwareMonitorApp()
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("[", "[", "[")  # 1.00s -> 0.25s
            await pilot.pause(0.4)
            assert calls["snapshot"] > 1
            assert app.refresh_interval == 0.25

            await pilot.press("p")
            paused_calls = calls["snapshot"]
            assert app.paused is True
            assert "PAUSED" in app.sub_title
            await pilot.pause(0.4)
            assert calls["snapshot"] == paused_calls

            await pilot.press("p")
            assert app.paused is False
            assert "LIVE" in app.sub_title
            await pilot.pause(0.4)
            assert calls["snapshot"] > paused_calls

            await pilot.press("]")
            assert app.refresh_interval == 0.5

    asyncio.run(run())


def test_interval_bounds(monkeypatch) -> None:
    _install_mocks(monkeypatch)

    async def run() -> None:
        app = HardwareMonitorApp()
        async with app.run_test() as pilot:
            await pilot.pause()
            for _ in range(10):
                await pilot.press("[")
            assert app.refresh_interval == 0.25
            for _ in range(30):
                await pilot.press("]")
            assert app.refresh_interval == 5.0
            assert "5.00s" in app.sub_title

    asyncio.run(run())


def test_history_records_non_paused_ticks_and_clears(monkeypatch) -> None:
    _install_mocks(monkeypatch)

    async def run() -> None:
        app = HardwareMonitorApp(history_capacity=2)
        async with app.run_test() as pilot:
            await pilot.pause()

            assert app.cpu_load_history.samples == (31.25,)
            assert app.cpu_core_load_history[0].samples == (12.5,)
            assert app.cpu_core_load_history[1].samples == (50.0,)
            assert app.gpu_load_history[0].samples == (42.0,)
            assert app.gpu_temp_history[0].samples == (65.0,)

            app.refresh_snapshot()
            app.refresh_snapshot()
            assert app.cpu_load_history.samples == (31.25, 31.25)
            assert len(app.cpu_core_load_history[0]) == 2

            await pilot.press("p")
            app.refresh_snapshot()
            assert app.cpu_load_history.samples == (31.25, 31.25)

            await pilot.press("p")
            assert len(app.cpu_load_history) == 2

            app.clear_history()
            assert len(app.cpu_load_history) == 0
            assert app.cpu_core_load_history == {}
            assert app.gpu_load_history == {}
            assert app.gpu_temp_history == {}

    asyncio.run(run())


def test_sixteen_core_render_fits_standard_pane(monkeypatch) -> None:
    snapshot = HardwareSnapshot(
        platform_label="Windows",
        cores=[
            CoreSample(core=index, load_pct=float(index * 6), freq_mhz=3200.0)
            for index in range(16)
        ],
        gpus=SNAPSHOT.gpus,
    )

    def fake_collect() -> HardwareSnapshot:
        return snapshot

    monkeypatch.setattr(app_module, "prime_cpu_counter", lambda: None)
    monkeypatch.setattr(app_module, "collect_snapshot", fake_collect)

    async def run() -> None:
        app = HardwareMonitorApp()
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            table = app.query_one("#cpu_table")
            gpu_panel = app.query_one("#gpu_panel")

            assert table.row_count == 16
            assert table.virtual_size.width <= table.size.width
            assert gpu_panel.size.width >= 27
            assert "░" in str(table.get_row_at(0)[2])
            assert "█" in str(table.get_row_at(15)[2])
            gpu_text = str(gpu_panel.render())
            assert "Trend:" in gpu_text
            assert "Temp trend:" in gpu_text
            assert all(len(line) <= 23 for line in gpu_text.splitlines())

    asyncio.run(run())


def test_q_exits_cleanly(monkeypatch) -> None:
    _install_mocks(monkeypatch)

    async def run() -> None:
        app = HardwareMonitorApp()
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("q")
            await pilot.pause()
            assert not app.is_running

    asyncio.run(run())
