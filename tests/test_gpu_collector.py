"""Unit tests for guarded NVIDIA GPU telemetry and snapshot assembly."""

from __future__ import annotations

from types import SimpleNamespace

from hw_tui import collector
from hw_tui.models import CoreSample, GpuSample, HardwareSnapshot

MIB = 1024 * 1024


class FakeNvml:
    NVML_TEMPERATURE_GPU = 0

    def __init__(self) -> None:
        self.calls: list[str] = []

    def nvmlInit(self) -> None:
        self.calls.append("init")

    def nvmlShutdown(self) -> None:
        self.calls.append("shutdown")

    def nvmlDeviceGetCount(self) -> int:
        return 1

    def nvmlDeviceGetHandleByIndex(self, index: int) -> str:
        return f"handle-{index}"

    def nvmlDeviceGetName(self, handle: str) -> bytes:
        return b"NVIDIA RTX \xff"

    def nvmlDeviceGetUtilizationRates(self, handle: str) -> SimpleNamespace:
        return SimpleNamespace(gpu=42)

    def nvmlDeviceGetMemoryInfo(self, handle: str) -> SimpleNamespace:
        return SimpleNamespace(used=2 * MIB, total=8 * MIB)

    def nvmlDeviceGetTemperature(self, handle: str, sensor: int) -> int:
        return 65


def test_read_nvidia_gpus_returns_empty_when_pynvml_missing(monkeypatch) -> None:
    monkeypatch.setattr(collector, "pynvml", None)

    assert collector.read_nvidia_gpus() == []


def test_read_nvidia_gpus_normalizes_devices_and_shuts_down(monkeypatch) -> None:
    fake = FakeNvml()
    monkeypatch.setattr(collector, "pynvml", fake)

    result = collector.read_nvidia_gpus()

    assert result == [
        GpuSample(
            name="NVIDIA RTX \ufffd",
            load_pct=42.0,
            mem_used_mb=2.0,
            mem_total_mb=8.0,
            temp_c=65.0,
        )
    ]
    assert fake.calls == ["init", "shutdown"]


def test_read_nvidia_gpus_handles_query_failure_and_shuts_down(monkeypatch) -> None:
    fake = FakeNvml()
    fake.nvmlDeviceGetCount = lambda: (_ for _ in ()).throw(RuntimeError("query failed"))
    monkeypatch.setattr(collector, "pynvml", fake)

    assert collector.read_nvidia_gpus() == []
    assert fake.calls == ["init", "shutdown"]


def test_read_nvidia_gpus_handles_init_failure_without_shutdown(monkeypatch) -> None:
    fake = FakeNvml()
    fake.nvmlInit = lambda: (_ for _ in ()).throw(RuntimeError("init failed"))
    monkeypatch.setattr(collector, "pynvml", fake)

    assert collector.read_nvidia_gpus() == []
    assert fake.calls == []


def test_read_nvidia_gpus_degrades_failed_metrics_to_none(monkeypatch) -> None:
    fake = FakeNvml()
    fake.nvmlDeviceGetUtilizationRates = lambda handle: (_ for _ in ()).throw(
        RuntimeError("load unavailable")
    )
    fake.nvmlDeviceGetMemoryInfo = lambda handle: (_ for _ in ()).throw(
        RuntimeError("vram unavailable")
    )
    fake.nvmlDeviceGetTemperature = lambda handle, sensor: (_ for _ in ()).throw(
        RuntimeError("temp unavailable")
    )
    monkeypatch.setattr(collector, "pynvml", fake)

    result = collector.read_nvidia_gpus()

    assert result == [
        GpuSample(
            name="NVIDIA RTX \ufffd",
            load_pct=None,
            mem_used_mb=None,
            mem_total_mb=None,
            temp_c=None,
        )
    ]
    assert fake.calls == ["init", "shutdown"]


def test_collect_snapshot_returns_empty_gpus_without_nvml(monkeypatch) -> None:
    cores = [CoreSample(core=0, load_pct=25.0, freq_mhz=None)]
    monkeypatch.setattr(collector, "pynvml", None)
    monkeypatch.setattr(collector, "read_cpu_cores", lambda: cores)
    monkeypatch.setattr(collector.platform, "system", lambda: "Windows")

    snapshot = collector.collect_snapshot()

    assert snapshot == HardwareSnapshot(
        platform_label="Windows",
        cores=cores,
        gpus=[],
    )
