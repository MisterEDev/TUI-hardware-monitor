# Feature 05b: Optional Windows Sensor Fallback Adapter

## Overview

Add an opt-in Windows secondary sensor adapter (e.g., LibreHardwareMonitor / WMI / AMD-Intel fallback) to fill missing GPU or thermal telemetry when `nvidia-ml-py` is absent or incomplete.

## Scope

### In Scope

- Create `src/hw_tui/backends/windows_sensors.py` behind guarded imports/probes and an explicit opt-in flag/env var.
- Normalize discovered GPUs/temperatures into `GpuSample` entries with source labeling.
- Add `tests/test_windows_sensors.py` covering disabled-by-default behavior, missing provider fallbacks, and malformed payloads.

### Out of Scope

- Linux/WSL `/proc` or `sysfs` backends, kernel driver installers, or Textual layout redesigns.

## Agent Implementation Instructions

1. Keep secondary Windows sensor probing opt-in and non-blocking so startup latency stays predictable.
2. Guard external COM/WMI/DLL/CLI calls in `try/except Exception:` and never leak handles or subprocesses.
3. Preserve `GpuSample` immutability and `None` / `N/A` semantics for unconfirmed readings.

## Acceptance Criteria

1. `python -m pytest tests/test_windows_sensors.py` passes without Windows admin privileges or external sensor tools.
2. When no secondary provider is present, `hw-tui` behaves identically to `01c` + `04b`.