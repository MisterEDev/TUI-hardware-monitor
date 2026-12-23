"""Unit tests for the collector backend contract and registry."""

from __future__ import annotations

import logging

from hw_tui import collector
from hw_tui.backends import BackendCapabilities, BackendRegistry, TelemetryBackend
from hw_tui.models import CoreSample, GpuSample, HardwareSnapshot


class FakeBackend(TelemetryBackend):
    def __init__(
        self,
        name: str,
        *,
        cores: list[CoreSample] | None = None,
        gpus: list[GpuSample] | None = None,
        supports_per_core_freq: bool = False,
        gpu_source: str | None = None,
        available: bool = True,
        error: Exception | None = None,
    ) -> None:
        self._name = name
        self._cores = cores
        self._gpus = gpus
        self._capabilities = BackendCapabilities(
            supports_per_core_freq=supports_per_core_freq,
            gpu_source=gpu_source,
        )
        self._available = available
        self._error = error
        self.cpu_reads = 0
        self.gpu_reads = 0

    @property
    def name(self) -> str:
        return self._name

    @property
    def capabilities(self) -> BackendCapabilities:
        return self._capabilities

    def is_available(self) -> bool:
        if isinstance(self._error, ProbeError):
            raise self._error
        return self._available

    def read_cpu_cores(self) -> list[CoreSample] | None:
        self.cpu_reads += 1
        if isinstance(self._error, ReadError):
            raise self._error
        return self._cores

    def read_gpus(self) -> list[GpuSample] | None:
        self.gpu_reads += 1
        if isinstance(self._error, ReadError):
            raise self._error
        return self._gpus


class ProbeError(Exception):
    pass


class ReadError(Exception):
    pass


def test_default_backends_have_deterministic_order_and_capabilities(
    monkeypatch,
) -> None:
    monkeypatch.setattr(collector.platform, "system", lambda: "Windows")
    backends = collector.default_backends()

    assert [backend.name for backend in backends] == ["psutil-cpu", "nvidia-nvml"]
    assert backends[0].capabilities == BackendCapabilities(
        supports_per_core_freq=True,
        gpu_source=None,
    )
    assert backends[1].capabilities == BackendCapabilities(
        supports_per_core_freq=False,
        gpu_source="nvidia",
    )


def test_registry_preserves_order_and_skips_duplicate_names() -> None:
    first = FakeBackend("primary")
    duplicate = FakeBackend("primary")
    secondary = FakeBackend("secondary")

    registry = BackendRegistry([first, duplicate, secondary])

    assert registry.backends == (first, secondary)
    assert registry.register(duplicate) is False


def test_cpu_falls_back_to_next_backend_when_primary_errors(
    caplog,
) -> None:
    failing = FakeBackend("broken", error=ReadError("boom"))
    unavailable = FakeBackend(
        "offline",
        cores=[CoreSample(core=0, load_pct=99.0, freq_mhz=100.0)],
        available=False,
    )
    fallback_cores = [CoreSample(core=0, load_pct=12.0, freq_mhz=2400.0)]
    fallback = FakeBackend("fallback", cores=fallback_cores)

    with caplog.at_level(logging.WARNING, logger="hw_tui.backends"):
        snapshot = BackendRegistry([failing, unavailable, fallback]).collect(
            "Linux"
        )

    assert snapshot == HardwareSnapshot(
        platform_label="Linux",
        cores=fallback_cores,
        gpus=[],
    )
    assert "broken" in caplog.text
    assert unavailable.cpu_reads == 0


def test_availability_probe_failure_is_logged_and_skipped(caplog) -> None:
    broken_probe = FakeBackend("probe-broken", error=ProbeError("no driver"))
    healthy = FakeBackend(
        "healthy",
        gpus=[GpuSample("GPU A", 10.0, 100.0, 1000.0, 40.0)],
    )

    with caplog.at_level(logging.WARNING, logger="hw_tui.backends"):
        snapshot = BackendRegistry([broken_probe, healthy]).collect("Windows")

    assert [gpu.name for gpu in snapshot.gpus] == ["GPU A"]
    assert "probe-broken" in caplog.text


def test_collect_snapshot_accepts_custom_backends_without_raising(monkeypatch) -> None:
    monkeypatch.setattr(collector.platform, "system", lambda: "Windows")
    backend = FakeBackend(
        "custom",
        cores=[CoreSample(core=0, load_pct=20.0, freq_mhz=None)],
        gpus=[GpuSample("GPU X", None, None, None, 55.0)],
    )

    snapshot = collector.collect_snapshot([backend])

    assert snapshot == HardwareSnapshot(
        platform_label="Windows",
        cores=[CoreSample(core=0, load_pct=20.0, freq_mhz=None)],
        gpus=[GpuSample("GPU X", None, None, None, 55.0)],
    )


def test_collect_snapshot_logs_errors_and_returns_partial_snapshot(
    monkeypatch, caplog
) -> None:
    monkeypatch.setattr(collector.platform, "system", lambda: "Windows")
    failing = FakeBackend("bad", error=ReadError("query failed"))
    healthy = FakeBackend(
        "good",
        cores=[CoreSample(core=0, load_pct=5.0, freq_mhz=None)],
    )

    with caplog.at_level(logging.WARNING, logger="hw_tui.backends"):
        snapshot = collector.collect_snapshot([failing, healthy])

    assert snapshot.cores == [CoreSample(core=0, load_pct=5.0, freq_mhz=None)]
    assert snapshot.gpus == []
    assert "query failed" in caplog.text


def test_gpu_duplicates_are_deduplicated_and_missing_metrics_merged() -> None:
    primary_gpu = GpuSample(
        name="NVIDIA GeForce RTX 4090",
        load_pct=42.0,
        mem_used_mb=None,
        mem_total_mb=24576.0,
        temp_c=None,
    )
    duplicate_secondary = GpuSample(
        name="  nvidia geforce   rtx 4090 ",
        load_pct=99.0,
        mem_used_mb=2048.0,
        mem_total_mb=None,
        temp_c=None,
    )
    other_gpu = GpuSample("AMD Radeon", None, None, None, None)

    primary = FakeBackend("primary", gpus=[primary_gpu, other_gpu])
    secondary = FakeBackend("secondary", gpus=[duplicate_secondary])

    snapshot = BackendRegistry([primary, secondary]).collect("Windows")

    assert snapshot.gpus == [
        GpuSample(
            name="NVIDIA GeForce RTX 4090",
            load_pct=42.0,
            mem_used_mb=2048.0,
            mem_total_mb=24576.0,
            temp_c=None,
        ),
        other_gpu,
    ]


def test_cpu_frequencies_filled_only_from_capable_secondary_sources() -> None:
    primary = FakeBackend(
        "cpu-primary",
        cores=[
            CoreSample(core=0, load_pct=10.0, freq_mhz=3000.0),
            CoreSample(core=1, load_pct=20.0, freq_mhz=None),
        ],
        supports_per_core_freq=True,
    )
    incapable = FakeBackend(
        "cpu-incapable",
        cores=[
            CoreSample(core=0, load_pct=0.0, freq_mhz=999.0),
            CoreSample(core=1, load_pct=0.0, freq_mhz=999.0),
        ],
        supports_per_core_freq=False,
    )
    capable = FakeBackend(
        "cpu-secondary",
        cores=[
            CoreSample(core=0, load_pct=0.0, freq_mhz=1111.0),
            CoreSample(core=1, load_pct=0.0, freq_mhz=4200.0),
        ],
        supports_per_core_freq=True,
    )

    snapshot = BackendRegistry([primary, incapable, capable]).collect("Linux")

    assert snapshot.cores == [
        CoreSample(core=0, load_pct=10.0, freq_mhz=3000.0),
        CoreSample(core=1, load_pct=20.0, freq_mhz=4200.0),
    ]
    assert incapable.cpu_reads == 0


def test_secondary_cannot_fabricate_missing_frequencies() -> None:
    primary = FakeBackend(
        "cpu-primary",
        cores=[CoreSample(core=0, load_pct=10.0, freq_mhz=None)],
        supports_per_core_freq=True,
    )
    secondary = FakeBackend(
        "cpu-secondary",
        cores=[CoreSample(core=0, load_pct=0.0, freq_mhz=None)],
        supports_per_core_freq=True,
    )

    snapshot = BackendRegistry([primary, secondary]).collect("Linux")

    assert snapshot.cores == [CoreSample(core=0, load_pct=10.0, freq_mhz=None)]
