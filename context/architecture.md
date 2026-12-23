# Architecture Context

## Stack

| Layer        | Technology                            | Role                                                           |
| ------------ | ------------------------------------- | -------------------------------------------------------------- |
| Runtime      | Python 3.10+ (Windows-first)          | Application runtime and packaging via `pyproject.toml`         |
| UI           | Textual + TCSS                        | Terminal user interface, tables, timers, and keybindings       |
| CPU Telemetry| `psutil`                              | Per-core utilization and clock-frequency polling               |
| GPU Telemetry| `nvidia-ml-py` (optional) / sensors   | GPU load, VRAM, and temperature (Windows-first; Linux later) |
| Packaging    | `setuptools` (`pyproject.toml`)       | Editable installs and `hw-tui` CLI entrypoint                  |

## System Boundaries

- `src/hw_tui/` — Application package root and CLI entrypoint (`app.py:main`)
- `src/hw_tui/models.py` — Typed snapshot dataclasses (`CoreSample`, `GpuSample`, `HardwareSnapshot` with optional `cpu_name`)
- `src/hw_tui/collector.py` — Hardware polling, cached CPU model name resolution, default backend wiring, and platform/sensor adapter logic (isolated from UI)
- `src/hw_tui/backends/` — Narrow `TelemetryBackend` contract, capability flags, deterministic merging registry, Linux/WSL platform detection with sysfs CPU backend and `/proc/cpuinfo` CPU name parsing (`linux.py`), and opt-in Windows sensor fallback (`windows_sensors.py`)
- `src/hw_tui/exporter.py` — Opt-in CSV/JSONL snapshot serialization and atomic file writing
- `tests/` — Unit and smoke tests for collectors, backend registry, fallbacks, snapshot formatting, and exports

## Storage Model

- **In-memory state**: Rolling sample buffers (e.g., `collections.deque`), pause/refresh state, and active UI snapshots live strictly in memory during a session.
- **Local files / Exports**: Optional user-triggered snapshots or logs (CSV/JSONL) and `styles.tcss` live on the local filesystem; no database or cloud blob storage is used.

## Auth and Access Model

- **Authentication**: None — this is a local terminal utility with no user accounts or network auth.
- **Ownership**: Single local user running the process in their terminal session.
- **Access control**: Governed by OS permissions rather than app roles; GPU/sensor APIs may require vendor drivers or elevated (Administrator) privileges on Windows, and missing permissions must degrade to `N/A` rather than failing startup.

## Invariants

1. Hardware polling and vendor SDK calls never run directly inside Textual widget rendering or event callbacks.
2. Missing GPU drivers, unsupported `psutil` frequency queries, or permission errors degrade gracefully to `N/A` / empty lists instead of crashing the TUI.
3. All cross-platform or WSL/Linux detection stays confined to `backends/` (with platform label wiring in the collector boundary) so the UI layer remains unchanged.
4. CPU counter priming and non-blocking polling (`interval=None`) are preserved so the refresh loop stays responsive.