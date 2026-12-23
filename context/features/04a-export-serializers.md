# Feature 04a: Snapshot & History Export Serializers

## Overview

Add explicit, opt-in serialization and atomic file-writing helpers for exporting the current `HardwareSnapshot` (and optional in-memory history) to CSV or JSONL.

## Scope

### In Scope

- Create `src/hw_tui/exporter.py` with `format_snapshot_csv()`, `format_snapshot_jsonl()`, and `write_export_file()`.
- Add `tests/test_exporter.py` covering CSV headers/rows, JSONL schema, `None`/`N/A` handling, and write errors.

### Out of Scope

- Textual keybindings (`04b`), automatic background logging, or SQLite/database storage.

## Agent Implementation Instructions

1. Normalize `None` fields cleanly (empty string or `N/A` in CSV; `null` in JSONL) without mutating snapshot dataclasses.
2. Write via a temporary file in the target directory and replace atomically (`os.replace`), cleaning up temp files on failure.
3. Return or raise structured errors that `app.py` can surface in a status banner without crashing the event loop.

## Acceptance Criteria

1. `python -m pytest tests/test_exporter.py` passes with zero hardware dependencies.
2. Exported CSV and JSONL files parse cleanly with Python's `csv` and `json` modules.