"""Unit tests for CPU model name resolution and panel title display."""

from __future__ import annotations

import asyncio

import pytest

from hw_tui import app as app_module
from hw_tui import collector
from hw_tui.app import HardwareMonitorApp
from hw_tui.backends import linux
from hw_tui.models import CoreSample, GpuSample, HardwareSnapshot


@pytest.fixture(autouse=True)
def _clear_cpu_name_cache():
    collector.read_cpu_name.cache_clear()
    yield
    collector.read_cpu_name.cache_clear()


def _snapshot(cpu_name: str | None) -> HardwareSnapshot:
    return HardwareSnapshot(
        platform_label="Linux",
        cores=[
            CoreSample(core=0, load_pct=10.0, freq_mhz=2400.0),
            CoreSample(core=1, load_pct=20.0, freq_mhz=2400.0),
        ],
        gpus=[
            GpuSample(
                name="Test GPU",
                load_pct=30.0,
                mem_used_mb=512.0,
                mem_total_mb=4096.0,
                temp_c=55.0,
            )
        ],
        cpu_name=cpu_name,
    )


def test_hardware_snapshot_defaults_cpu_name_to_none() -> None:
    snapshot = HardwareSnapshot(
        platform_label="Linux",
        cores=[CoreSample(core=0, load_pct=5.0, freq_mhz=None)],
        gpus=[],
    )

    assert snapshot.cpu_name is None


def test_parse_proc_cpuinfo_returns_first_model_name_normalized() -> None:
    cpuinfo = """
processor\t: 0
model name\t:   Fake   CPU   Model  9000  \n
processor\t: 1
model name\t: Other CPU
""".strip()

    assert linux.parse_cpu_model_name(cpuinfo) == "Fake CPU Model 9000"
    assert linux.parse_cpu_model_name("processor : 0\n") is None
    assert linux.parse_cpu_model_name("") is None


def test_linux_cpu_name_reads_proc_cpuinfo() -> None:
    cpuinfo = "processor : 0\nmodel name : Fake Linux CPU\n"
    assert (
        linux.read_linux_cpu_name(
            proc_cpuinfo_path="/proc/cpuinfo",
            read_text_fn=lambda path: cpuinfo,
            platform_processor=lambda: "unused",
        )
        == "Fake Linux CPU"
    )


def test_linux_cpu_name_falls_back_to_platform_processor(monkeypatch) -> None:
    def deny(path):
        raise OSError("unreadable")

    monkeypatch.setattr(collector.platform, "system", lambda: "Linux")
    monkeypatch.setattr(linux, "read_text", deny)
    monkeypatch.setattr(
        collector.platform,
        "processor",
        lambda: "  x86_64   Virtual CPU  ",
    )

    assert collector.read_cpu_name() == "x86_64 Virtual CPU"


def test_collector_cpu_name_caches_linux_resolution(monkeypatch) -> None:
    reads = {"count": 0}

    def reader(path):
        reads["count"] += 1
        return f"model name : CPU revision {reads['count']}\n"

    monkeypatch.setattr(collector.platform, "system", lambda: "Linux")
    monkeypatch.setattr(linux, "read_text", reader)

    assert collector.read_cpu_name() == "CPU revision 1"
    assert collector.read_cpu_name() == "CPU revision 1"
    assert reads["count"] == 1

    collector.read_cpu_name.cache_clear()
    assert collector.read_cpu_name() == "CPU revision 2"
    assert reads["count"] == 2


def test_windows_cpu_name_prefers_processor_identifier(monkeypatch) -> None:
    monkeypatch.setattr(collector.platform, "system", lambda: "Windows")
    monkeypatch.setenv(
        "PROCESSOR_IDENTIFIER",
        "  Intel64 Family 6 Model 158 Stepping 10, GenuineIntel  ",
    )

    assert (
        collector.read_cpu_name()
        == "Intel64 Family 6 Model 158 Stepping 10, GenuineIntel"
    )


def test_windows_cpu_name_falls_back_to_platform_processor(monkeypatch) -> None:
    monkeypatch.setattr(collector.platform, "system", lambda: "Windows")
    monkeypatch.delenv("PROCESSOR_IDENTIFIER", raising=False)
    monkeypatch.setattr(
        collector.platform,
        "processor",
        lambda: "  AMD64   Family 25 Model 80  ",
    )

    assert collector.read_cpu_name() == "AMD64 Family 25 Model 80"


def test_linux_cpu_name_returns_none_when_all_sources_unavailable(monkeypatch) -> None:
    def deny(path):
        raise OSError("unreadable")

    monkeypatch.setattr(collector.platform, "system", lambda: "Linux")
    monkeypatch.setattr(linux, "read_text", deny)
    monkeypatch.setattr(collector.platform, "processor", lambda: "   ")

    assert collector.read_cpu_name() is None


def test_windows_cpu_name_returns_none_when_all_sources_unavailable(
    monkeypatch,
) -> None:
    monkeypatch.setattr(collector.platform, "system", lambda: "Windows")
    monkeypatch.delenv("PROCESSOR_IDENTIFIER", raising=False)
    monkeypatch.setattr(collector.platform, "processor", lambda: None)

    assert collector.read_cpu_name() is None


def test_collect_snapshot_includes_resolved_cpu_name(monkeypatch) -> None:
    monkeypatch.setattr(collector, "read_cpu_name", lambda: "Fake CPU")

    snapshot = collector.collect_snapshot([])

    assert snapshot.cpu_name == "Fake CPU"


def test_cpu_panel_border_title_shows_cpu_name_and_core_count(monkeypatch) -> None:
    monkeypatch.setattr(app_module, "prime_cpu_counter", lambda: None)
    monkeypatch.setattr(
        app_module, "collect_snapshot", lambda: _snapshot("Fake CPU")
    )

    async def run() -> None:
        app = HardwareMonitorApp()
        async with app.run_test() as pilot:
            await pilot.pause()
            panel = app.query_one("#cpu-panel")
            assert panel.border_title == "Fake CPU (2 cores)"

    asyncio.run(run())


def test_cpu_panel_border_title_falls_back_to_cpu(monkeypatch) -> None:
    monkeypatch.setattr(app_module, "prime_cpu_counter", lambda: None)
    monkeypatch.setattr(app_module, "collect_snapshot", lambda: _snapshot(None))

    async def run() -> None:
        app = HardwareMonitorApp()
        async with app.run_test() as pilot:
            await pilot.pause()
            panel = app.query_one("#cpu-panel")
            assert panel.border_title == "CPU (2 cores)"

    asyncio.run(run())
