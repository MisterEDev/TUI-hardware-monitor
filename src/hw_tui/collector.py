"""Hardware telemetry collection via psutil and optional NVML."""

from __future__ import annotations

import os
import platform
from collections.abc import Iterable, Mapping
from dataclasses import replace
from functools import lru_cache

import psutil

from .backends import (
    BackendCapabilities,
    BackendRegistry,
    TelemetryBackend,
    linux,
)
from .models import CoreSample, GpuSample, HardwareSnapshot

try:
    import pynvml
except ImportError:
    pynvml = None

_BYTES_PER_MIB = 1024 * 1024


def prime_cpu_counter() -> None:
    """Prime psutil's non-blocking per-core CPU percentage counters."""

    psutil.cpu_percent(interval=None, percpu=True)


def _normalize_cpu_name(value: object) -> str | None:
    """Strip and collapse whitespace in a CPU model name."""

    if not isinstance(value, str):
        return None
    cleaned = " ".join(value.split())
    return cleaned or None


def read_windows_cpu_name(
    *,
    env: Mapping[str, str] | None = None,
    processor_fn: object | None = None,
) -> str | None:
    """Resolve a CPU model name on Windows, falling back to platform info."""

    values = os.environ if env is None else env
    raw_identifier = values.get("PROCESSOR_IDENTIFIER")
    name = _normalize_cpu_name(raw_identifier)
    if name is not None:
        return name
    read_processor = platform.processor if processor_fn is None else processor_fn
    try:
        raw_processor = read_processor()
    except Exception:
        return None
    return _normalize_cpu_name(raw_processor)


@lru_cache(maxsize=1)
def read_cpu_name() -> str | None:
    """Resolve and cache the CPU model string once for the session."""

    if platform.system() == "Linux":
        return linux.read_linux_cpu_name()
    return read_windows_cpu_name()


def read_cpu_cores() -> list[CoreSample]:
    """Read per-core utilization and frequencies without blocking."""

    loads = psutil.cpu_percent(interval=None, percpu=True)
    frequencies = _read_cpu_frequencies(len(loads))
    return [
        CoreSample(core=index, load_pct=float(load), freq_mhz=frequencies[index])
        for index, load in enumerate(loads)
    ]


def read_nvidia_gpus() -> list[GpuSample]:
    """Read NVIDIA GPU telemetry through NVML when available."""

    module = pynvml
    if module is None:
        return []

    initialized = False
    try:
        module.nvmlInit()
        initialized = True
        device_count = int(module.nvmlDeviceGetCount())
        gpus: list[GpuSample] = []
        for index in range(device_count):
            try:
                handle = module.nvmlDeviceGetHandleByIndex(index)
            except Exception:
                continue
            gpus.append(_read_nvidia_device(module, handle, index))
        return gpus
    except Exception:
        return []
    finally:
        if initialized:
            try:
                module.nvmlShutdown()
            except Exception:
                pass


class PsutilCpuBackend(TelemetryBackend):
    """Primary CPU backend backed by psutil."""

    name = "psutil-cpu"

    @property
    def capabilities(self) -> BackendCapabilities:
        return BackendCapabilities(
            supports_per_core_freq=True,
            gpu_source=None,
        )

    def read_cpu_cores(self) -> list[CoreSample] | None:
        return read_cpu_cores()


class NvidiaGpuBackend(TelemetryBackend):
    """Primary GPU backend backed by guarded NVML bindings."""

    name = "nvidia-nvml"

    @property
    def capabilities(self) -> BackendCapabilities:
        return BackendCapabilities(
            supports_per_core_freq=False,
            gpu_source="nvidia",
        )

    def read_gpus(self) -> list[GpuSample] | None:
        if platform.system() == "Linux":
            return linux.read_linux_nvidia_gpus(read_nvidia_gpus)
        return read_nvidia_gpus()


_WINDOWS_SENSORS_ENV = "HW_TUI_ENABLE_WINDOWS_SENSORS"


def default_backends() -> tuple[TelemetryBackend, ...]:
    """Return the telemetry backends in deterministic order."""

    backends: list[TelemetryBackend] = []
    if platform.system() != "Windows":
        backends.append(linux.LinuxCpuBackend())
    backends.extend([PsutilCpuBackend(), NvidiaGpuBackend()])
    if _WINDOWS_SENSORS_ENV in os.environ:
        from .backends import windows_sensors

        if windows_sensors.windows_sensors_enabled():
            backends.append(windows_sensors.WindowsSensorBackend())
    return tuple(backends)


def collect_snapshot(
    backends: Iterable[TelemetryBackend] | None = None,
) -> HardwareSnapshot:
    """Collect a complete CPU/GPU snapshot for the current platform."""

    selected = default_backends() if backends is None else backends
    registry = BackendRegistry(selected)
    snapshot = registry.collect(linux.platform_label(platform.system()))
    return replace(snapshot, cpu_name=read_cpu_name())


def _read_nvidia_device(module: object, handle: object, index: int) -> GpuSample:
    """Normalize one NVML device, degrading individual failures to ``None``."""

    try:
        raw_name = module.nvmlDeviceGetName(handle)
        name = _decode_gpu_name(raw_name, index)
    except Exception:
        name = f"NVIDIA GPU {index}"

    try:
        utilization = module.nvmlDeviceGetUtilizationRates(handle)
        load_pct = _optional_float(getattr(utilization, "gpu", None))
    except Exception:
        load_pct = None

    try:
        memory = module.nvmlDeviceGetMemoryInfo(handle)
        mem_used_mb = _bytes_to_mib(getattr(memory, "used", None))
        mem_total_mb = _bytes_to_mib(getattr(memory, "total", None))
    except Exception:
        mem_used_mb = None
        mem_total_mb = None

    try:
        temperature = module.nvmlDeviceGetTemperature(
            handle,
            getattr(module, "NVML_TEMPERATURE_GPU", 0),
        )
        temp_c = _optional_float(temperature)
    except Exception:
        temp_c = None

    return GpuSample(
        name=name,
        load_pct=load_pct,
        mem_used_mb=mem_used_mb,
        mem_total_mb=mem_total_mb,
        temp_c=temp_c,
    )


def _decode_gpu_name(raw_name: object, index: int) -> str:
    """Decode NVML device names safely into text."""

    if isinstance(raw_name, bytes):
        return raw_name.decode("utf-8", errors="replace")
    if isinstance(raw_name, str) and raw_name:
        return raw_name
    if raw_name is None:
        return f"NVIDIA GPU {index}"
    return str(raw_name)


def _bytes_to_mib(value: int | float | None) -> float | None:
    if value is None:
        return None
    return float(value) / _BYTES_PER_MIB


def _optional_float(value: object) -> float | None:
    if value is None:
        return None
    return float(value)


def _read_cpu_frequencies(cores: int) -> list[float | None]:
    """Return one MHz frequency per core, using safe fallbacks."""

    try:
        per_core = psutil.cpu_freq(percpu=True)
    except NotImplementedError:
        return _aggregate_frequencies(cores)

    if not per_core:
        return _aggregate_frequencies(cores)

    readings = [_current_frequency(entry) for entry in per_core]
    fallback = readings[0]
    if fallback is None:
        fallback = _read_aggregate_frequency()

    frequencies: list[float | None] = []
    for index in range(cores):
        if index < len(readings) and readings[index] is not None:
            frequencies.append(readings[index])
        else:
            frequencies.append(fallback)
    return frequencies


def _current_frequency(reading: object) -> float | None:
    current = getattr(reading, "current", None)
    return float(current) if current is not None else None


def _read_aggregate_frequency() -> float | None:
    try:
        aggregate = psutil.cpu_freq()
    except NotImplementedError:
        return None
    return _current_frequency(aggregate) if aggregate else None


def _aggregate_frequencies(cores: int) -> list[float | None]:
    """Fall back to a single aggregate frequency, or ``None`` per core."""

    frequency = _read_aggregate_frequency()
    return [frequency] * cores
