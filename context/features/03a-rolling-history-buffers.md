# Feature 03a: Rolling CPU & GPU History Buffers

## Overview

Add bounded in-memory history buffers (`collections.deque`) so `hw-tui` retains recent per-core/aggregate CPU and GPU samples during a session without disk persistence.

## Scope

### In Scope

- Create `src/hw_tui/history.py` with a fixed-capacity ring buffer helper for recent load/temperature samples.
- Wire `HardwareMonitorApp` to push new samples on non-paused ticks and clear/reset cleanly if needed.
- Add `tests/test_history.py` verifying capacity eviction, ordering, and empty-buffer behavior.

### Out of Scope

- Sparkline/bar rendering widgets (`03b`), CSV/JSONL file export, or database/disk storage.

## Agent Implementation Instructions

1. Use `collections.deque(maxlen=capacity)` with explicit validation (`capacity > 0`).
2. Keep history updates strictly in memory inside the app/controller layer—never inside `models.py` dataclasses or widget paint methods.
3. Do not record samples while `paused` is `True`.

## Acceptance Criteria

1. `python -m pytest tests/test_history.py` passes with zero hardware dependencies.
2. Oldest samples drop off automatically once `maxlen` is exceeded.