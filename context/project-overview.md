# hw-tui

## Overview

`hw-tui` is a cross-platform terminal hardware monitor built in Python with Textual for developers and power users who want live per-core CPU utilization, clock speeds, and GPU telemetry in one keyboard-driven view. It solves the friction of switching between Task Manager, vendor overlays, and CLI tools during local workloads, starting with a Windows-first development workflow before adding Linux/WSL backends.

## Goals

1. Display live per-core CPU load percentages and clock frequencies (or explicit `N/A` fallbacks) on a 1-second default refresh cadence.
2. Surface GPU telemetry (utilization, VRAM usage, and temperature when supported) alongside CPU data without blocking the UI thread.
3. Keep hardware polling, vendor SDK calls, and TCSS presentation strictly decoupled behind typed snapshot dataclasses so Linux/WSL adapters can be added later.

## Core User Flow

1. Activate the project virtual environment and run `hw-tui` from a Windows terminal.
2. Inspect the live per-core CPU table/grid and GPU summary panel updating in real time.
3. Press `p` to pause/resume polling, adjust the refresh interval, or press `q` to exit cleanly.
4. Optionally trigger a snapshot or log export if testing a workload, then review the saved output.

## Features

### CPU Telemetry

- Per-core utilization percentages via non-blocking `psutil` polling (`interval=None` after startup priming).
- Per-core or fallback aggregate clock speeds in MHz with safe `None` / `N/A` handling.

### GPU Telemetry & TUI Controls

- Guarded GPU metric collection (starting with NVIDIA via `nvidia-ml-py` and graceful degradation when absent or unprivileged).
- Textual layout with `DataTable` / panel widgets, `styles.tcss` styling, and keyboard shortcuts (`q`, `p`, refresh controls).

## Scope

### In Scope

- Native Windows-first development, editable `pyproject.toml` packaging, and the `hw-tui` CLI entrypoint.
- Decoupled `models.py`, `collector.py`, and Textual `App` / widget layers.
- Unit and fallback tests for snapshot parsing and missing-driver edge cases.

### Out of Scope

- Web UI, remote dashboards, multi-user accounts, authentication, or cloud storage.
- Automatic background telemetry persistence or database-backed history.
- Full Linux/WSL and multi-vendor kernel sensor parity in v1 (deferred after Windows core stability).

## Success Criteria

1. Running `hw-tui` in an activated Windows `.venv` launches cleanly and renders all logical CPU cores plus the GPU panel without crashing when GPU APIs are unavailable.
2. Toggling pause (`p`) stops live counter mutations and quitting (`q`) shuts down cleanly with no leaked NVML handles or background tasks.
3. Collector unit tests pass with mocked `psutil` and GPU outputs, verifying `N/A` fallbacks for missing frequencies or drivers.