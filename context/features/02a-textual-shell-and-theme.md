# Feature 02a: Textual App Shell & Theme

## Overview

Create the `styles.tcss` dark-terminal stylesheet and a minimal `HardwareMonitorApp` + `main()` entrypoint so `hw-tui` launches cleanly without crashing.

## Scope

### In Scope

- Create `src/hw_tui/styles.tcss` using the dark-only tokens and border conventions from `UI Context`.
- Create `src/hw_tui/app.py` with `HardwareMonitorApp`, `Header`, `Footer`, empty container slots, and `main()`.

### Out of Scope

- Live `collector.py` polling, `DataTable` population, GPU formatting, or export features.

## Agent Implementation Instructions

1. Load `styles.tcss` via `CSS_PATH = "styles.tcss"` on `HardwareMonitorApp` (relative to `app.py`).
2. Keep `#0b0f14` base, `#121821` surface, `#e6edf3` primary text, `#7d8590` muted text, `#38bdf8` accent, `#263241` borders, `#34d399` success, and `#f87171` error tokens in `styles.tcss`.
3. Provide `main()` so `pyproject.toml`'s `hw-tui = "hw_tui.app:main"` script runs the app.

## Acceptance Criteria

1. Running `hw-tui` opens a full-screen dark Textual viewport with `Header` and `Footer` and exits cleanly with `Ctrl+C`.
2. No raw hex color literals are scattered inside `app.py`.