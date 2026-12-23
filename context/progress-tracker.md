# Progress Tracker

Update this file after every meaningful implementation
change.

## Current Phase

- Phase 1 in progress: packaging & snapshot models complete

## Current Goal

- Set up the Windows-first `hw-tui` repository skeleton and verify per-core CPU telemetry via `psutil`.

## Completed

- **Feature 01a: Packaging & Snapshot Models**
  - Added `pyproject.toml` with `setuptools` `src/` package discovery, `requires-python = ">=3.10"`, `textual`/`psutil` dependencies, optional `nvidia` extra (`nvidia-ml-py`), and `hw-tui = "hw_tui.app:main"` script entrypoint.
  - Added `src/hw_tui/__init__.py` and `src/hw_tui/models.py` with frozen `CoreSample`, `GpuSample`, and `HardwareSnapshot` dataclasses.
  - Added `format_pct`, `format_mhz`, and `format_vram` helpers returning `"N/A"` for `None`/missing-total inputs without mutating dataclasses.
  - Verified `pip install -e .` in the local `.venv`, `hw-tui` entrypoint registration, model imports/instantiation with `None` fields, and formatter fallbacks.

## In Progress

- None.

## Next Up

- Implement the decoupled `collector.py` CPU/GPU polling layer (including the `psutil` per-core smoke path and guarded `nvidia-ml-py` support).
- Verify editable install and telemetry in a native Windows `.venv`.
- Add the Textual `app.py` / `styles.tcss` UI layer.

## Open Questions

- Which GPU vendor/sensor path is primary on the target Windows PC (NVIDIA via `nvidia-ml-py`, or multi-vendor via LibreHardwareMonitor)?
- Should the initial TUI use a side-by-side table + GPU card layout or add sparkline/history buffers right away?

## Architecture Decisions

- **Windows-first development**: Developing in native Windows before Linux/WSL avoids WSL virtualization quirks around per-core clocks and GPU sensors while keeping the UI decoupled.
- **Explicit snapshot dataclasses & guarded GPU imports**: Isolating `psutil` and optional `nvidia-ml-py` calls in `collector.py` prevents missing drivers or permission errors from crashing Textual rendering.
- **`src/` layout + `pyproject.toml` script entrypoint**: Enables editable installs (`pip install -e .`) and a clean `hw-tui` CLI command.

## Session Notes

- Repository is currently being scoped from WSL, with plans to clone and run the dev loop in Windows PowerShell/Terminal.
- Feature 01a editable install and model checks passed in the local Linux `.venv`; Windows `.venv` verification is still pending.
- `hw-tui` is registered in the environment, but its `hw_tui.app:main` target will only resolve once the out-of-scope `app.py` is added.
- Linux/WSL backend adapters are deferred until the Windows collector and Textual layout are working.
