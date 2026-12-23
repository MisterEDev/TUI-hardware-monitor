# Feature 02c: Keybindings & TUI Tests

## Overview

Add core keyboard controls (`q` quit, `p` pause/resume, refresh interval adjustments) and automated Textual pilot tests using mocked collectors.

## Scope

### In Scope

- Bind `q` (quit), `p` (toggle pause with visible status indicator), and `[` / `]` or `-` / `+` (adjust polling interval within safe bounds, e.g., 0.25s–5.0s).
- Add `tests/test_app.py` using Textual's `run_test()` pilot with monkeypatched `collect_snapshot()`.

### Out of Scope

- CSV/JSONL snapshot export, history sparklines, or multi-vendor GPU drivers.

## Agent Implementation Instructions

1. Replace the active timer cleanly when the refresh interval changes so duplicate intervals do not stack.
2. Surface `PAUSED` and current interval state in the header/status bar without blocking the event loop.
3. In `tests/test_app.py`, verify initial render, `p` pause toggle, and `q` clean shutdown with deterministic mock snapshots.

## Acceptance Criteria

1. `python -m pytest tests/test_app.py` passes with zero hardware dependencies.
2. Toggling `p` stops `collect_snapshot()` calls during the paused window; pressing `q` exits cleanly.