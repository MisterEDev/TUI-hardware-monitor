# Feature 05a: Collector Protocol & Backend Registry

## Overview

Define a narrow collector interface and registry so `hw-tui` can combine primary `psutil`/NVML readers with optional secondary sensor sources without branching on vendor/OS details in `app.py`.

## Scope

### In Scope

- Add `src/hw_tui/backends/__init__.py` and `src/hw_tui/backends/base.py` defining a `TelemetryBackend` protocol/ABC and capability flags (`supports_per_core_freq`, `gpu_source`).
- Update `collector.py` to accept/select backends in deterministic order while preserving `HardwareSnapshot` as the sole UI contract.
- Add `tests/test_backend_registry.py` verifying fallback ordering and deduplication.

### Out of Scope

- Concrete LibreHardwareMonitor/WMI bridge implementation (`05b`), Linux/WSL adapters, or Textual UI changes.

## Agent Implementation Instructions

1. Keep `collect_snapshot()` backward-compatible with existing `01b`/`01c` callers and monkeypatch targets.
2. Prefer explicit `None` values over fabricated metrics when merging secondary sources.
3. Log/surface backend selection errors cleanly without raising out of `collect_snapshot()`.

## Acceptance Criteria

1. `python -m pytest tests/test_backend_registry.py` passes with zero hardware dependencies.
2. Existing `tests/test_cpu_collector.py` and `tests/test_gpu_collector.py` continue to pass unchanged.