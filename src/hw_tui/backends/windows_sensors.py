"""Opt-in Windows secondary sensor backend (LibreHardwareMonitor/WMI)."""

from __future__ import annotations

import logging
import math
import os
import platform
from abc import ABC
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass

from ..models import GpuSample
from .base import BackendCapabilities, TelemetryBackend

logger = logging.getLogger(__name__)

ENV_VAR = "HW_TUI_ENABLE_WINDOWS_SENSORS"
SOURCE_LABEL = "windows-sensors"
_TRUE_VALUES = {"1", "true", "yes", "on"}

try:
    import wmi  # type: ignore[import-not-found]
except Exception:
    wmi = None


@dataclass(frozen=True)
class SensorGpuReading:
    """Raw GPU reading returned by a Windows sensor provider."""

    name: str | None
    load_pct: float | None = None
    mem_used_mb: float | None = None
    mem_total_mb: float | None = None
    temp_c: float | None = None


class WindowsSensorProvider(ABC):
    """Minimal interface for a Windows sensor data provider."""

    @property
    def source(self) -> str:
        return type(self).__name__

    def is_available(self) -> bool:
        return True

    def read(self) -> Iterable[object] | None:
        return None


class LibreHardwareMonitorProvider(WindowsSensorProvider):
    """Best-effort LibreHardwareMonitor WMI reader (no subprocesses)."""

    namespace = r"root\LibreHardwareMonitor"

    @property
    def source(self) -> str:
        return "librehardwaremonitor"

    def is_available(self) -> bool:
        return wmi is not None

    def read(self) -> list[SensorGpuReading] | None:
        module = wmi
        if module is None:
            return None
        connection = None
        try:
            connection = module.WMI(namespace=self.namespace)
            sensors = list(connection.Sensor())
            hardware = (
                list(connection.Hardware())
                if hasattr(connection, "Hardware")
                else []
            )
            return _read_lhm_sensors(sensors, hardware)
        except Exception as exc:
            logger.warning(
                "LibreHardwareMonitor WMI probe failed: %s", exc
            )
            return None
        finally:
            connection = None


def windows_sensors_enabled(env: Mapping[str, str] | None = None) -> bool:
    """Return whether the opt-in Windows sensor backend is enabled."""

    values = os.environ if env is None else env
    return values.get(ENV_VAR, "").strip().lower() in _TRUE_VALUES


class WindowsSensorBackend(TelemetryBackend):
    """Opt-in secondary backend that fills missing GPU/thermal telemetry."""

    name = "windows-sensors"

    def __init__(
        self,
        *,
        enabled: bool | None = None,
        provider: WindowsSensorProvider | None = None,
        platform_system: Callable[[], str] | None = None,
    ) -> None:
        self._enabled = enabled
        self._provider = provider or LibreHardwareMonitorProvider()
        self._platform_system = platform_system

    @property
    def capabilities(self) -> BackendCapabilities:
        return BackendCapabilities(
            supports_per_core_freq=False,
            gpu_source=self._source_label(),
        )

    def is_available(self) -> bool:
        if not self._opt_in():
            return False
        if self._platform_name() != "Windows":
            return False
        try:
            return bool(self._provider.is_available())
        except Exception as exc:
            logger.warning(
                "Windows sensor provider %s availability probe failed: %s",
                self._provider_source(),
                exc,
            )
            return False

    def read_gpus(self) -> list[GpuSample]:
        if not self.is_available():
            return []
        try:
            payload = self._provider.read()
        except Exception as exc:
            logger.warning(
                "Windows sensor provider %s read failed: %s",
                self._provider_source(),
                exc,
            )
            return []
        return normalize_windows_sensor_gpus(payload, self._source_label())

    def _opt_in(self) -> bool:
        if self._enabled is not None:
            return self._enabled
        return windows_sensors_enabled()

    def _platform_name(self) -> str:
        try:
            if self._platform_system is not None:
                return self._platform_system()
            return platform.system()
        except Exception:
            return ""

    def _provider_source(self) -> str:
        try:
            source = self._provider.source
        except Exception:
            source = None
        if isinstance(source, str) and source.strip():
            return source.strip()
        return type(self._provider).__name__

    def _source_label(self) -> str:
        return f"{SOURCE_LABEL}:{self._provider_source()}"


def normalize_windows_sensor_gpus(
    payload: Iterable[object] | None,
    source_label: str,
) -> list[GpuSample]:
    """Validate raw sensor payloads and normalize them into ``GpuSample``s."""

    if payload is None:
        return []
    if isinstance(payload, (str, bytes, Mapping)):
        logger.warning("Ignoring malformed Windows sensor payload")
        return []
    try:
        items = list(payload)
    except Exception as exc:
        logger.warning("Could not iterate Windows sensor payload: %s", exc)
        return []

    normalized: list[GpuSample] = []
    for item in items:
        try:
            sample = _normalize_reading(item, source_label)
        except Exception as exc:
            logger.debug("Skipping malformed Windows sensor entry: %s", exc)
            sample = None
        if sample is not None:
            normalized.append(sample)
    return normalized


def _normalize_reading(item: object, source_label: str) -> GpuSample | None:
    if item is None:
        return None
    if not isinstance(item, (SensorGpuReading, Mapping)) and not hasattr(
        item, "__dict__"
    ):
        return None

    name = _clean_name(_lookup(item, ("name", "gpu_name", "Name")))
    if name is None:
        return None

    load_pct = _optional_percentage(_lookup(item, ("load_pct", "load", "LoadPct")))
    mem_used_mb = _optional_nonnegative(
        _lookup(
            item,
            (
                "mem_used_mb",
                "memory_used_mb",
                "mem_used",
                "MemoryUsedMB",
            ),
        )
    )
    mem_total_mb = _optional_nonnegative(
        _lookup(
            item,
            (
                "mem_total_mb",
                "memory_total_mb",
                "mem_total",
                "MemoryTotalMB",
            ),
        )
    )
    temp_c = _optional_temperature(
        _lookup(item, ("temp_c", "temperature_c", "temp", "Temperature"))
    )
    return GpuSample(
        name=name,
        load_pct=load_pct,
        mem_used_mb=mem_used_mb,
        mem_total_mb=mem_total_mb,
        temp_c=temp_c,
        source=source_label,
    )


def _lookup(item: object, names: tuple[str, ...]) -> object:
    if isinstance(item, Mapping):
        lowered = {str(key).lower(): value for key, value in item.items()}
        for name in names:
            key = name.lower()
            if key in lowered:
                return lowered[key]
        return None
    for name in names:
        if hasattr(item, name):
            return getattr(item, name)
    return None


def _clean_name(value: object) -> str | None:
    if isinstance(value, bytes):
        text = value.decode("utf-8", errors="replace")
    elif isinstance(value, str):
        text = value
    else:
        return None
    cleaned = " ".join(text.split())
    return cleaned or None


def _optional_float(value: object) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def _optional_percentage(value: object) -> float | None:
    number = _optional_float(value)
    if number is None or number < 0.0 or number > 100.0:
        return None
    return number


def _optional_nonnegative(value: object) -> float | None:
    number = _optional_float(value)
    if number is None or number < 0.0:
        return None
    return number


def _optional_temperature(value: object) -> float | None:
    number = _optional_float(value)
    if number is None or number < -273.15 or number > 1000.0:
        return None
    return number


def _read_lhm_sensors(
    sensors: list[object],
    hardware: list[object],
) -> list[SensorGpuReading]:
    """Group LibreHardwareMonitor sensors by GPU hardware identifier."""

    hardware_names: dict[str, str] = {}
    for entry in hardware:
        if not _is_gpu_hardware(entry):
            continue
        identifier = _clean_text(getattr(entry, "Identifier", None))
        name = _clean_name(getattr(entry, "Name", None))
        if identifier is not None and name is not None:
            hardware_names[identifier] = name

    grouped: dict[str, dict[str, object]] = {}
    for sensor in sensors:
        sensor_name = _clean_text(getattr(sensor, "Name", ""))
        sensor_type = _clean_text(getattr(sensor, "SensorType", ""))
        identifier = _clean_text(getattr(sensor, "Identifier", None))
        parent = _clean_text(getattr(sensor, "Parent", None))
        if parent is None and identifier is not None:
            parent = identifier.split("/", 2)[1] if identifier.startswith("/") else identifier
            parent = f"/{parent}" if identifier.startswith("/") and parent else parent
        group_name = hardware_names.get(parent or "") if parent else None
        if group_name is None:
            continue
        value = _optional_float(getattr(sensor, "Value", None))
        if value is None:
            continue

        key = parent or group_name
        reading = grouped.setdefault(key, {"name": group_name})
        lowered_type = sensor_type.lower()
        lowered_name = sensor_name.lower()
        if "temperature" in lowered_type or "temp" in lowered_name:
            if (
                reading.get("temp_c") is None
                or "core" in lowered_name
                or "gpu" in lowered_name
            ):
                reading["temp_c"] = value
        elif "load" in lowered_type or "load" in lowered_name:
            if 0.0 <= value <= 100.0:
                if (
                    reading.get("load_pct") is None
                    or "core" in lowered_name
                    or "gpu" in lowered_name
                ):
                    reading["load_pct"] = value
        elif "memory used" in lowered_name or "vram used" in lowered_name:
            if value >= 0.0:
                reading["mem_used_mb"] = value
        elif "memory total" in lowered_name or "vram total" in lowered_name:
            if value >= 0.0:
                reading["mem_total_mb"] = value

    readings: list[SensorGpuReading] = []
    for reading in grouped.values():
        if all(
            reading.get(field) is None
            for field in ("load_pct", "mem_used_mb", "mem_total_mb", "temp_c")
        ):
            continue
        readings.append(
            SensorGpuReading(
                name=_clean_name(reading.get("name")),
                load_pct=_optional_percentage(reading.get("load_pct")),
                mem_used_mb=_optional_nonnegative(reading.get("mem_used_mb")),
                mem_total_mb=_optional_nonnegative(reading.get("mem_total_mb")),
                temp_c=_optional_temperature(reading.get("temp_c")),
            )
        )
    return readings


def _is_gpu_hardware(entry: object) -> bool:
    hardware_type = (_clean_text(getattr(entry, "HardwareType", "")) or "").lower()
    identifier = (_clean_text(getattr(entry, "Identifier", "")) or "").lower()
    name = (_clean_text(getattr(entry, "Name", "")) or "").lower()
    if hardware_type and any(
        token in hardware_type
        for token in ("gpu", "graphics", "nvidia", "radeon")
    ):
        return True
    if identifier.startswith("/gpu") or "/gpu" in identifier:
        return True
    return any(
        token in name
        for token in (
            "gpu",
            "geforce",
            "radeon",
            "nvidia",
            "graphics",
            "arc",
        )
    )


def _clean_text(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


__all__ = [
    "ENV_VAR",
    "SOURCE_LABEL",
    "LibreHardwareMonitorProvider",
    "SensorGpuReading",
    "WindowsSensorBackend",
    "WindowsSensorProvider",
    "normalize_windows_sensor_gpus",
    "windows_sensors_enabled",
]
