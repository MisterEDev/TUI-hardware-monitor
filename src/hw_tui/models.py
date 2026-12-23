"""Typed telemetry snapshots and presentation formatting helpers."""

from __future__ import annotations

from dataclasses import dataclass

NA = "N/A"


@dataclass(frozen=True)
class CoreSample:
    """Telemetry for a single logical CPU core."""

    core: int
    load_pct: float
    freq_mhz: float | None


@dataclass(frozen=True)
class GpuSample:
    """Telemetry for a single GPU; unavailable readings are ``None``."""

    name: str
    load_pct: float | None
    mem_used_mb: float | None
    mem_total_mb: float | None
    temp_c: float | None


@dataclass(frozen=True)
class HardwareSnapshot:
    """A complete point-in-time hardware reading."""

    platform_label: str
    cores: list[CoreSample]
    gpus: list[GpuSample]


def format_pct(value: float | None) -> str:
    """Format a percentage reading, or ``N/A`` when unavailable."""

    if value is None:
        return NA
    return f"{value:.1f}%"


def format_mhz(value: float | None) -> str:
    """Format a clock frequency in MHz, or ``N/A`` when unavailable."""

    if value is None:
        return NA
    return f"{value:.0f} MHz"


def format_vram(used_mb: float | None, total_mb: float | None) -> str:
    """Format VRAM usage against total capacity, or ``N/A`` if incomplete."""

    if used_mb is None or total_mb is None or total_mb <= 0:
        return NA
    return f"{used_mb:.0f} / {total_mb:.0f} MB"


def format_temp(value: float | None) -> str:
    """Format a temperature in Celsius, or ``N/A`` when unavailable."""

    if value is None:
        return NA
    return f"{value:.1f}°C"
