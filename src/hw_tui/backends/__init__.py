"""Telemetry backend contract and deterministic registry."""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable
from dataclasses import replace
from typing import TypeVar

from ..models import CoreSample, GpuSample, HardwareSnapshot
from .base import BackendCapabilities, TelemetryBackend
from .linux import (
    LinuxCpuBackend,
    detect_platform_label,
    is_wsl,
    platform_label,
)

logger = logging.getLogger(__name__)

_T = TypeVar("_T")


class BackendRegistry:
    """Select and merge telemetry backends in deterministic registration order."""

    def __init__(self, backends: Iterable[TelemetryBackend] = ()) -> None:
        self._backends: list[TelemetryBackend] = []
        self._names: set[str] = set()
        for backend in backends:
            self.register(backend)

    @property
    def backends(self) -> tuple[TelemetryBackend, ...]:
        """Registered backends in deterministic order."""

        return tuple(self._backends)

    def register(self, backend: TelemetryBackend) -> bool:
        """Register a backend once; return ``False`` for duplicates."""

        name = self._backend_name(backend)
        if name in self._names:
            logger.debug("Ignoring duplicate telemetry backend %s", name)
            return False
        self._names.add(name)
        self._backends.append(backend)
        return True

    def collect(self, platform_label: str) -> HardwareSnapshot:
        """Collect and merge telemetry without raising backend failures."""

        return HardwareSnapshot(
            platform_label=platform_label,
            cores=self._collect_cpu_cores(),
            gpus=self._collect_gpus(),
        )

    def _collect_cpu_cores(self) -> list[CoreSample]:
        selected_index: int | None = None
        merged: list[CoreSample] = []

        for index, backend in enumerate(self._backends):
            if not self._is_available(backend):
                continue
            cores = self._read(
                backend, "read_cpu_cores", backend.read_cpu_cores, CoreSample
            )
            if not cores:
                continue
            selected_index = index
            merged = list(cores)
            break

        if selected_index is None:
            return []

        for backend in self._backends[selected_index + 1 :]:
            capabilities = self._capabilities(backend)
            if capabilities is None or not capabilities.supports_per_core_freq:
                continue
            if not self._is_available(backend):
                continue
            extra_cores = self._read(
                backend, "read_cpu_cores", backend.read_cpu_cores, CoreSample
            )
            if not extra_cores:
                continue
            merged = _merge_core_frequencies(merged, extra_cores)
        return merged

    def _collect_gpus(self) -> list[GpuSample]:
        merged: list[GpuSample] = []
        index_by_key: dict[str, int] = {}

        for backend in self._backends:
            if not self._is_available(backend):
                continue
            gpus = self._read(
                backend, "read_gpus", backend.read_gpus, GpuSample
            )
            if not gpus:
                continue
            for gpu in gpus:
                key = _gpu_key(gpu.name)
                if not key:
                    key = f"__unnamed_{len(merged)}"
                existing_index = index_by_key.get(key)
                if existing_index is None:
                    index_by_key[key] = len(merged)
                    merged.append(gpu)
                else:
                    merged[existing_index] = _merge_gpu_samples(
                        merged[existing_index], gpu
                    )
        return merged

    def _backend_name(self, backend: TelemetryBackend) -> str:
        try:
            value = backend.name
        except Exception:
            value = None
        if isinstance(value, str) and value.strip():
            return value.strip()
        return f"{type(backend).__module__}.{type(backend).__qualname__}"

    def _capabilities(self, backend: TelemetryBackend) -> BackendCapabilities | None:
        try:
            capabilities = backend.capabilities
        except Exception as exc:
            logger.warning(
                "Could not read capabilities for telemetry backend %s: %s",
                self._backend_name(backend),
                exc,
            )
            return None
        if not isinstance(capabilities, BackendCapabilities):
            logger.warning(
                "Ignoring invalid capabilities for telemetry backend %s",
                self._backend_name(backend),
            )
            return None
        return capabilities

    def _is_available(self, backend: TelemetryBackend) -> bool:
        try:
            available = bool(backend.is_available())
        except Exception as exc:
            logger.warning(
                "Telemetry backend %s availability check failed: %s",
                self._backend_name(backend),
                exc,
            )
            return False
        if not available:
            logger.debug(
                "Telemetry backend %s is unavailable", self._backend_name(backend)
            )
        return available

    def _read(
        self,
        backend: TelemetryBackend,
        method_name: str,
        reader: object,
        item_type: type[_T],
    ) -> list[_T] | None:
        if not callable(reader):
            logger.warning(
                "Telemetry backend %s has no callable %s",
                self._backend_name(backend),
                method_name,
            )
            return None
        try:
            result = reader()
        except Exception as exc:
            logger.warning(
                "Telemetry backend %s failed during %s: %s",
                self._backend_name(backend),
                method_name,
                exc,
            )
            return None
        if result is None:
            return None
        if not isinstance(result, list) or not all(
            isinstance(item, item_type) for item in result
        ):
            logger.warning(
                "Telemetry backend %s returned invalid %s data",
                self._backend_name(backend),
                method_name,
            )
            return None
        return result


def _gpu_key(name: str) -> str:
    """Normalize GPU names so duplicate sources collapse deterministically."""

    return " ".join(name.split()).casefold()


def _merge_core_frequencies(
    primary: list[CoreSample],
    secondary: list[CoreSample],
) -> list[CoreSample]:
    """Fill only missing per-core frequencies from a secondary source."""

    fallback_by_core = {
        sample.core: sample.freq_mhz
        for sample in secondary
        if sample.freq_mhz is not None
    }
    if not fallback_by_core:
        return primary
    merged: list[CoreSample] = []
    for sample in primary:
        if sample.freq_mhz is None and sample.core in fallback_by_core:
            merged.append(replace(sample, freq_mhz=fallback_by_core[sample.core]))
        else:
            merged.append(sample)
    return merged


def _merge_gpu_samples(existing: GpuSample, incoming: GpuSample) -> GpuSample:
    """Merge missing metrics from a duplicate GPU into the existing sample."""

    return GpuSample(
        name=existing.name or incoming.name,
        load_pct=_prefer(existing.load_pct, incoming.load_pct),
        mem_used_mb=_prefer(existing.mem_used_mb, incoming.mem_used_mb),
        mem_total_mb=_prefer(existing.mem_total_mb, incoming.mem_total_mb),
        temp_c=_prefer(existing.temp_c, incoming.temp_c),
        source=_prefer(existing.source, incoming.source),
    )


def _prefer(current: _T | None, incoming: _T | None) -> _T | None:
    return current if current is not None else incoming


__all__ = [
    "BackendCapabilities",
    "BackendRegistry",
    "LinuxCpuBackend",
    "TelemetryBackend",
    "detect_platform_label",
    "is_wsl",
    "platform_label",
]
