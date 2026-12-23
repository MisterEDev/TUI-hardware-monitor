"""Narrow telemetry backend contract."""

from __future__ import annotations

from abc import ABC
from dataclasses import dataclass

from ..models import CoreSample, GpuSample


@dataclass(frozen=True)
class BackendCapabilities:
    """Feature flags describing what a telemetry backend can provide."""

    supports_per_core_freq: bool = False
    gpu_source: str | None = None


class TelemetryBackend(ABC):
    """Minimal interface for a primary or secondary telemetry source."""

    @property
    def name(self) -> str:
        """Stable backend identifier used for ordering/logging."""

        return type(self).__name__

    @property
    def capabilities(self) -> BackendCapabilities:
        """Capabilities advertised by this backend."""

        return BackendCapabilities()

    def is_available(self) -> bool:
        """Return whether this backend can be queried right now."""

        return True

    def read_cpu_cores(self) -> list[CoreSample] | None:
        """Return CPU core samples, or ``None`` when unavailable."""

        return None

    def read_gpus(self) -> list[GpuSample] | None:
        """Return GPU samples, or ``None`` when unavailable."""

        return None
