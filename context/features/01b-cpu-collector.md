# Feature 01b: Non-Blocking CPU Collector

## Overview

Implement non-blocking per-core CPU utilization and frequency polling in `src/hw_tui/collector.py`, plus focused unit tests.

## Scope

### In Scope

- Add `prime_cpu_counter()` and `read_cpu_cores()` in `src/hw_tui/collector.py`.
- Add `tests/test_cpu_collector.py` covering normal cores, frequency fallback, and `NotImplementedError`.

### Out of Scope

- GPU polling, `HardwareSnapshot` aggregation, or Textual UI.

## Agent Implementation Instructions

1. Always pass `interval=None, percpu=True` to `psutil.cpu_percent()`; never block with `interval > 0`.
2. Call `psutil.cpu_freq(percpu=True)` inside `try/except NotImplementedError:`; fall back to aggregate `psutil.cpu_freq().current`, then `None` per core.
3. Return `list[CoreSample]` with zero-based `core` indices.
4. In `tests/test_cpu_collector.py`, use `monkeypatch` to test normal output, missing/short `cpu_freq` lists, and `NotImplementedError`.

## Acceptance Criteria

1. `pytest tests/test_cpu_collector.py` passes with no hardware dependencies.
2. Unavailable frequencies produce `freq_mhz=None` instead of raising.