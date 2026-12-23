# Feature 02b: CPU & GPU Live Panels

## Overview

Wire `HardwareMonitorApp` to `prime_cpu_counter()` and `collect_snapshot()` on a timer so per-core CPU load/speeds and GPU telemetry render side by side.

## Scope

### In Scope

- Add a `DataTable(id="cpu_table")` showing core index, formatted load %, and formatted clock speed (MHz or `N/A`).
- Add a `Static(id="gpu_panel")` showing GPU name, load %, VRAM used/total, and temperature (or an explicit no-GPU/unavailable message).
- Prime CPU counters in `on_mount()` and schedule a 1.0s refresh timer.

### Out of Scope

- Pause/interval/export keybindings, sparklines/history buffers, or Linux/WSL backends.

## Agent Implementation Instructions

1. Call `prime_cpu_counter()` once in `on_mount()` before the first `collect_snapshot()` tick.
2. Reuse `models.py` formatting helpers (`format_pct`, `format_mhz`, `format_vram`) rather than duplicating `N/A` checks in `app.py`.
3. Update existing rows or clear/re-add columns cleanly so repeated ticks do not duplicate columns or leak layout state.

## Acceptance Criteria

1. `hw-tui` displays every logical CPU core and updates values on a ~1s cadence.
2. Missing GPU metrics or empty GPU lists render cleanly in `#gpu_panel` without raising.