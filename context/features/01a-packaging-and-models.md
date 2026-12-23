# Feature 01a: Packaging & Snapshot Models

## Overview

Create the `src/` package layout, `pyproject.toml` CLI entrypoint, and typed telemetry dataclasses with formatting helpers.

## Scope

### In Scope

- Create `pyproject.toml` (`setuptools` `src/` discovery, `textual`, `psutil`, optional `nvidia` extra `nvidia-ml-py`, script `hw-tui = "hw_tui.app:main"`).
- Create `src/hw_tui/__init__.py` and `src/hw_tui/models.py` with `CoreSample`, `GpuSample`, and `HardwareSnapshot`.
- Add formatting helpers in `models.py`: `format_pct`, `format_mhz`, and `format_vram`.

### Out of Scope

- Collector polling (`collector.py`), Textual UI (`app.py`, `styles.tcss`), or test suites.

## Agent Implementation Instructions

1. Use `[tool.setuptools.packages.find]` with `where = ["src"]` and `requires-python = ">=3.10"`.
2. Define `@dataclass(frozen=True)` for `CoreSample(core: int, load_pct: float, freq_mhz: float | None)`, `GpuSample(name: str, load_pct: float | None, mem_used_mb: float | None, mem_total_mb: float | None, temp_c: float | None)`, and `HardwareSnapshot(platform_label: str, cores: list[CoreSample], gpus: list[GpuSample])`.
3. Implement `format_pct`, `format_mhz`, and `format_vram` to return `"N/A"` for `None` or missing totals without mutating dataclasses.

## Acceptance Criteria

1. `pip install -e .` succeeds in a Windows `.venv` and registers `hw-tui`.
2. Importing `hw_tui.models` and instantiating all three dataclasses works with `None` fields.