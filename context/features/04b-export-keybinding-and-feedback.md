# Feature 04b: Export Keybinding & Status Feedback

## Overview

Wire an explicit export action (`e`) in `HardwareMonitorApp` with clear success/error feedback in the UI and pilot test coverage.

## Scope

### In Scope

- Add a status line/banner widget (`Static(id="status_bar")`) in `app.py` and `styles.tcss` using `--state-success` and `--state-error` tokens.
- Bind `e` to export a timestamped snapshot file under an `exports/` directory (or user-selected path) without blocking the UI thread.
- Add `tests/test_app_export.py` verifying export triggers file creation and surfaces failure messages cleanly.

### Out of Scope

- Continuous background recording, multi-vendor GPU drivers, or Linux/WSL backend routing.

## Agent Implementation Instructions

1. Only write files on explicit user action (`e`); never auto-export on timers.
2. Surface the saved path or failure reason in `#status_bar` and keep `hw-tui` responsive if disk writes fail.
3. In `tests/test_app_export.py`, use `tmp_path` and monkeypatch `write_export_file()` so tests never pollute the repo.

## Acceptance Criteria

1. `python -m pytest tests/test_app_export.py` passes with zero hardware dependencies.
2. Pressing `e` in `hw-tui` writes a snapshot file and updates `#status_bar` with confirmation or error text.