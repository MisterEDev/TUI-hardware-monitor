"""Typed telemetry snapshots and presentation formatting helpers."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

NA = "N/A"
BAR_FILLED = "█"
BAR_EMPTY = "░"
SPARK_BLOCKS = "▁▂▃▄▅▆▇█"
SPARK_MISSING = " "
DEFAULT_BAR_WIDTH = 10
DEFAULT_SPARKLINE_WIDTH = 20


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
    source: str | None = None


@dataclass(frozen=True)
class HardwareSnapshot:
    """A complete point-in-time hardware reading."""

    platform_label: str
    cores: list[CoreSample]
    gpus: list[GpuSample]
    cpu_name: str | None = None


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


def format_bar(value: float | None, width: int = DEFAULT_BAR_WIDTH) -> str:
    """Render a clamped percentage meter using terminal block glyphs."""

    if value is None:
        return NA
    effective_width = max(0, width)
    if effective_width == 0:
        return ""
    clamped = max(0.0, min(100.0, float(value)))
    filled = int(clamped * effective_width / 100.0 + 0.5)
    filled = max(0, min(effective_width, filled))
    return f"{BAR_FILLED * filled}{BAR_EMPTY * (effective_width - filled)}"


def format_sparkline(
    values: Sequence[float | None],
    width: int = DEFAULT_SPARKLINE_WIDTH,
) -> str:
    """Render recent samples as a bounded sparkline, or ``N/A`` if empty."""

    effective_width = max(0, width)
    if effective_width == 0:
        return ""
    window = list(values)[-effective_width:]
    if not window or all(value is None for value in window):
        return NA

    highest_index = len(SPARK_BLOCKS) - 1
    glyphs: list[str] = []
    for value in window:
        if value is None:
            glyphs.append(SPARK_MISSING)
            continue
        clamped = max(0.0, min(100.0, float(value)))
        index = int(clamped * highest_index / 100.0 + 0.5)
        index = max(0, min(highest_index, index))
        glyphs.append(SPARK_BLOCKS[index])
    return "".join(glyphs)
