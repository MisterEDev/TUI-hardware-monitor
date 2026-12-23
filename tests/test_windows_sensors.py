"""Unit tests for the opt-in Windows secondary sensor backend."""

from __future__ import annotations

import logging
from dataclasses import FrozenInstanceError
from types import SimpleNamespace

import pytest

from hw_tui import collector
from hw_tui.backends import BackendRegistry
from hw_tui.backends import windows_sensors
from hw_tui.backends.windows_sensors import (
    ENV_VAR,
    LibreHardwareMonitorProvider,
    SensorGpuReading,
    WindowsSensorBackend,
    WindowsSensorProvider,
    normalize_windows_sensor_gpus,
    windows_sensors_enabled,
)
from hw_tui.models import CoreSample, GpuSample


class StubProvider(WindowsSensorProvider):
    def __init__(
        self,
        payload: object = None,
        *,
        source: str = "stub",
        available: bool = True,
        available_error: Exception | None = None,
        read_error: Exception | None = None,
    ) -> None:
        self._payload = payload
        self._source = source
        self._available = available
        self._available_error = available_error
        self._read_error = read_error

    @property
    def source(self) -> str:
        return self._source

    def is_available(self) -> bool:
        if self._available_error is not None:
            raise self._available_error
        return self._available

    def read(self) -> object:
        if self._read_error is not None:
            raise self._read_error
        return self._payload


def test_windows_sensors_disabled_by_default(monkeypatch) -> None:
    monkeypatch.delenv(ENV_VAR, raising=False)
    provider = StubProvider(
        [SensorGpuReading(name="AMD Radeon", temp_c=55.0)],
        source="stub",
    )
    backend = WindowsSensorBackend(
        provider=provider,
        platform_system=lambda: "Windows",
    )

    assert windows_sensors_enabled() is False
    assert backend.is_available() is False
    assert backend.read_gpus() == []
    assert backend.capabilities.gpu_source == "windows-sensors:stub"


def test_windows_sensors_env_var_opts_in_default_backends(monkeypatch) -> None:
    monkeypatch.delenv(ENV_VAR, raising=False)
    monkeypatch.setattr(collector.platform, "system", lambda: "Windows")
    assert [backend.name for backend in collector.default_backends()] == [
        "psutil-cpu",
        "nvidia-nvml",
    ]

    for value in ("1", "true", "YES", "on"):
        assert windows_sensors_enabled({ENV_VAR: value}) is True

    assert windows_sensors_enabled({ENV_VAR: "0"}) is False
    monkeypatch.setenv(ENV_VAR, "1")
    assert [backend.name for backend in collector.default_backends()] == [
        "psutil-cpu",
        "nvidia-nvml",
        "windows-sensors",
    ]


def test_explicit_disabled_flag_wins_over_env(monkeypatch) -> None:
    monkeypatch.setenv(ENV_VAR, "1")
    provider = StubProvider([SensorGpuReading("GPU", temp_c=50.0)])
    backend = WindowsSensorBackend(
        enabled=False,
        provider=provider,
        platform_system=lambda: "Windows",
    )

    assert backend.is_available() is False
    assert backend.read_gpus() == []


def test_non_windows_platform_never_probes_provider() -> None:
    provider = StubProvider(read_error=AssertionError("should not be called"))
    backend = WindowsSensorBackend(
        enabled=True,
        provider=provider,
        platform_system=lambda: "Linux",
    )

    assert backend.is_available() is False
    assert backend.read_gpus() == []


def test_missing_wmi_provider_degrades_to_empty(monkeypatch) -> None:
    monkeypatch.setattr(windows_sensors, "wmi", None)
    provider = LibreHardwareMonitorProvider()
    backend = WindowsSensorBackend(
        enabled=True,
        provider=provider,
        platform_system=lambda: "Windows",
    )

    assert provider.is_available() is False
    assert backend.is_available() is False
    assert backend.read_gpus() == []


def test_normalizes_readings_with_source_label_and_none_metrics() -> None:
    provider = StubProvider(
        [
            SensorGpuReading(
                name="AMD Radeon RX 6800",
                load_pct=35.0,
                mem_used_mb=None,
                mem_total_mb=16384.0,
                temp_c=None,
            )
        ],
        source="stub",
    )
    backend = WindowsSensorBackend(
        enabled=True,
        provider=provider,
        platform_system=lambda: "Windows",
    )

    gpus = backend.read_gpus()

    assert gpus == [
        GpuSample(
            name="AMD Radeon RX 6800",
            load_pct=35.0,
            mem_used_mb=None,
            mem_total_mb=16384.0,
            temp_c=None,
            source="windows-sensors:stub",
        )
    ]
    with pytest.raises(FrozenInstanceError):
        gpus[0].temp_c = 50.0  # type: ignore[misc]


def test_malformed_payloads_are_skipped_without_raising(caplog) -> None:
    payload = [
        None,
        42,
        "not-a-reading",
        {"name": ""},
        {"Name": 123},
        {"name": "  Weird GPU  ", "load_pct": 150, "mem_used_mb": "oops"},
        {
            "name": "Good GPU",
            "load_pct": "55.5",
            "mem_used_mb": 1024,
            "mem_total_mb": 8192,
            "temp_c": 60,
        },
    ]

    with caplog.at_level(logging.DEBUG, logger="hw_tui.backends.windows_sensors"):
        gpus = normalize_windows_sensor_gpus(payload, "windows-sensors:stub")

    assert gpus == [
        GpuSample(
            name="Weird GPU",
            load_pct=None,
            mem_used_mb=None,
            mem_total_mb=None,
            temp_c=None,
            source="windows-sensors:stub",
        ),
        GpuSample(
            name="Good GPU",
            load_pct=55.5,
            mem_used_mb=1024.0,
            mem_total_mb=8192.0,
            temp_c=60.0,
            source="windows-sensors:stub",
        ),
    ]


@pytest.mark.parametrize(
    "payload",
    [None, 42, "bad payload", {"name": "single mapping"}],
)
def test_non_sequence_payloads_return_empty(payload: object) -> None:
    assert normalize_windows_sensor_gpus(payload, "windows-sensors:stub") == []


def test_sensor_values_are_sanitized_without_fabrication() -> None:
    gpus = normalize_windows_sensor_gpus(
        [
            {
                "name": b"GPU \xff",
                "load_pct": True,
                "mem_used_mb": -1,
                "mem_total_mb": float("inf"),
                "temp_c": float("nan"),
            }
        ],
        "windows-sensors:stub",
    )

    assert gpus == [
        GpuSample(
            name="GPU \ufffd",
            load_pct=None,
            mem_used_mb=None,
            mem_total_mb=None,
            temp_c=None,
            source="windows-sensors:stub",
        )
    ]


def test_provider_probe_and_read_failures_are_logged(caplog) -> None:
    probe_backend = WindowsSensorBackend(
        enabled=True,
        provider=StubProvider(available_error=RuntimeError("probe failed")),
        platform_system=lambda: "Windows",
    )
    read_backend = WindowsSensorBackend(
        enabled=True,
        provider=StubProvider(read_error=RuntimeError("read failed")),
        platform_system=lambda: "Windows",
    )

    with caplog.at_level(logging.WARNING, logger="hw_tui.backends.windows_sensors"):
        assert probe_backend.is_available() is False
        assert probe_backend.read_gpus() == []
        assert read_backend.read_gpus() == []

    assert "probe failed" in caplog.text
    assert "read failed" in caplog.text


class FakeWmiModule:
    def __init__(self, connection: object = None, error: Exception | None = None):
        self._connection = connection
        self._error = error
        self.calls: list[str] = []

    def WMI(self, *, namespace: str):
        self.calls.append(namespace)
        if self._error is not None:
            raise self._error
        return self._connection


class FakeWmiConnection:
    def __init__(self, sensors: list[object], hardware: list[object]) -> None:
        self._sensors = sensors
        self._hardware = hardware

    def Sensor(self):
        return self._sensors

    def Hardware(self):
        return self._hardware


def test_librehardwaremonitor_provider_groups_wmi_sensors(monkeypatch) -> None:
    connection = FakeWmiConnection(
        sensors=[
            SimpleNamespace(
                Identifier="/gpu0/load/0",
                Parent="/gpu0",
                Name="GPU Core",
                SensorType="Load",
                Value=42,
            ),
            SimpleNamespace(
                Identifier="/gpu0/temperature/0",
                Parent="/gpu0",
                Name="GPU Core",
                SensorType="Temperature",
                Value=65,
            ),
            SimpleNamespace(
                Identifier="/gpu0/smalldata/0",
                Parent="/gpu0",
                Name="GPU Memory Used",
                SensorType="SmallData",
                Value=2048,
            ),
            SimpleNamespace(
                Identifier="/gpu0/smalldata/1",
                Parent="/gpu0",
                Name="GPU Memory Total",
                SensorType="SmallData",
                Value=8192,
            ),
            SimpleNamespace(
                Identifier="/cpu0/temperature/0",
                Parent="/cpu0",
                Name="CPU Package",
                SensorType="Temperature",
                Value=55,
            ),
        ],
        hardware=[
            SimpleNamespace(Identifier="/gpu0", Name="NVIDIA RTX 4090"),
            SimpleNamespace(Identifier="/cpu0", Name="AMD Ryzen"),
        ],
    )
    fake_wmi = FakeWmiModule(connection)
    monkeypatch.setattr(windows_sensors, "wmi", fake_wmi)
    backend = WindowsSensorBackend(
        enabled=True,
        platform_system=lambda: "Windows",
    )

    gpus = backend.read_gpus()

    assert gpus == [
        GpuSample(
            name="NVIDIA RTX 4090",
            load_pct=42.0,
            mem_used_mb=2048.0,
            mem_total_mb=8192.0,
            temp_c=65.0,
            source="windows-sensors:librehardwaremonitor",
        )
    ]
    assert fake_wmi.calls == [LibreHardwareMonitorProvider.namespace]


def test_librehardwaremonitor_wmi_failure_returns_empty(monkeypatch) -> None:
    monkeypatch.setattr(
        windows_sensors,
        "wmi",
        FakeWmiModule(error=RuntimeError("access denied")),
    )
    backend = WindowsSensorBackend(
        enabled=True,
        platform_system=lambda: "Windows",
    )

    assert backend.read_gpus() == []


def test_backend_registry_merges_secondary_windows_metrics_by_name() -> None:
    provider = StubProvider(
        [
            {
                "name": "NVIDIA RTX 4090",
                "load_pct": 99.0,
                "temp_c": 70.0,
            },
            {"name": "AMD Radeon", "temp_c": 58.0},
        ],
        source="stub",
    )
    windows_backend = WindowsSensorBackend(
        enabled=True,
        provider=provider,
        platform_system=lambda: "Windows",
    )

    class PrimaryBackend(windows_sensors.TelemetryBackend):
        name = "primary"

        def read_cpu_cores(self):
            return [CoreSample(core=0, load_pct=20.0, freq_mhz=None)]

        def read_gpus(self):
            return [
                GpuSample(
                    name="NVIDIA RTX 4090",
                    load_pct=40.0,
                    mem_used_mb=1024.0,
                    mem_total_mb=8192.0,
                    temp_c=None,
                    source="nvidia",
                )
            ]

    snapshot = BackendRegistry([PrimaryBackend(), windows_backend]).collect(
        "Windows"
    )

    assert snapshot.gpus == [
        GpuSample(
            name="NVIDIA RTX 4090",
            load_pct=40.0,
            mem_used_mb=1024.0,
            mem_total_mb=8192.0,
            temp_c=70.0,
            source="nvidia",
        ),
        GpuSample(
            name="AMD Radeon",
            load_pct=None,
            mem_used_mb=None,
            mem_total_mb=None,
            temp_c=58.0,
            source="windows-sensors:stub",
        ),
    ]
