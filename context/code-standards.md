# Code Standards

## General

- Keep modules small and single-purpose (models, hardware collectors, TUI app, and CLI entrypoint stay separate).
- Fix root causes (driver fallbacks, permission checks, counter priming), rather than layering workarounds inside UI timers.
- Do not mix hardware polling, vendor SDK calls, or file I/O with Textual widget rendering or keybinding handlers.

## Python

- Target Python 3.10+ with type annotations on public functions, dataclasses, and backend boundaries.
- Avoid `Any` and untyped dicts for telemetry—use explicit dataclasses (`CoreSample`, `GpuSample`, `HardwareSnapshot`) and `None` for unavailable readings.
- Validate and sanitize external/driver data at collector boundaries (decode `bytes` safely, guard against `None`/empty lists, and catch vendor SDK exceptions).

## Textual

- Keep `App` and widget classes focused on layout, keybindings, and rendering snapshots; schedule polling via timers rather than blocking loops.
- Prime non-blocking `psutil` counters once at startup and reuse `interval=None` on ticks.
- Format missing or unprivileged metrics consistently (e.g., `N/A`) inside presentation helpers rather than scattering conditionals across tables.

## Styling (TCSS)

- Define layout, spacing, and color roles in `styles.tcss` / theme tokens rather than scattering inline style overrides across Python code.
- Keep terminal layouts responsive to narrow panes and high core counts (tables, grids, and threshold highlights).

## Collector & Backend Boundaries

- Normalize driver/SDK outputs into snapshot dataclasses before returning from any reader function.
- Isolate optional dependencies (such as `nvidia-ml-py`) behind guarded imports and `try/except` blocks with clean `finally` cleanup (e.g., NVML shutdown).
- Keep future Linux/WSL adapters behind the same collector interface so UI code does not branch on OS flags.
- Keep external GPU command probes guarded with explicit `subprocess.run(timeout=1.0, shell=False)`, defensive CSV parsing, and empty-list degradation when binaries are missing or outputs are malformed.

## Data and Storage

- Keep live samples, rolling `deque` histories, and pause/interval state in memory during a session.
- Write optional CSV/JSONL exports or snapshots only on explicit user action, with atomic/safe paths and clear error reporting.
- Do not persist raw telemetry histories automatically in the background unless enabled as an opt-in feature.

## File Organization

- `src/hw_tui/` — Package code, `main()` CLI entrypoint, and Textual `App` / widgets
- `src/hw_tui/models.py` — Typed telemetry dataclasses and formatting helpers
- `src/hw_tui/collector.py` — CPU (`psutil`) and GPU polling logic plus platform detection
- `src/hw_tui/backends/` — `TelemetryBackend` protocol/ABC, capability flags, deterministic backend registry/merging, Linux/WSL detection + sysfs CPU backend + guarded `nvidia-smi` GPU fallback, and opt-in Windows sensor fallback adapter
- `src/hw_tui/exporter.py` — Opt-in CSV/JSONL snapshot serializers and atomic export writer
- `tests/` — Unit tests for snapshot parsing, missing-driver fallbacks, collector edge cases, and exports