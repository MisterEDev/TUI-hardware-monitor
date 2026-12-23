# Progress Tracker

Update this file after every meaningful implementation
change.

## Current Phase

- Phase 1 in progress: packaging, models, CPU collector, and guarded NVIDIA GPU collector complete

## Current Goal

- Set up the Windows-first `hw-tui` repository skeleton and verify per-core CPU telemetry via `psutil`.

## Completed

- **Feature 01a: Packaging & Snapshot Models**
  - Added `pyproject.toml` with `setuptools` `src/` package discovery, `requires-python = ">=3.10"`, `textual`/`psutil` dependencies, optional `nvidia` extra (`nvidia-ml-py`), and `hw-tui = "hw_tui.app:main"` script entrypoint.
  - Added `src/hw_tui/__init__.py` and `src/hw_tui/models.py` with frozen `CoreSample`, `GpuSample`, and `HardwareSnapshot` dataclasses.
  - Added `format_pct`, `format_mhz`, and `format_vram` helpers returning `"N/A"` for `None`/missing-total inputs without mutating dataclasses.
  - Verified `pip install -e .` in the local `.venv`, `hw-tui` entrypoint registration, model imports/instantiation with `None` fields, and formatter fallbacks.
- **Feature 01b: Non-Blocking CPU Collector**
  - Added `prime_cpu_counter()` and `read_cpu_cores()` in `src/hw_tui/collector.py` using non-blocking `psutil.cpu_percent(interval=None, percpu=True)` and zero-based `CoreSample` indices.
  - Added per-core frequency collection with aggregate `psutil.cpu_freq()` fallback on `NotImplementedError`, then `None` per core when frequencies are unavailable or missing.
  - Added `tests/test_cpu_collector.py` covering priming, normal reads, short/empty frequency lists, aggregate fallback, and `NotImplementedError` handling.
  - Verified `pytest tests/test_cpu_collector.py` passes locally (5 tests).
- **Feature 01c: Guarded NVIDIA GPU Collector**
  - Added guarded optional `pynvml` import and `read_nvidia_gpus()` in `src/hw_tui/collector.py`, returning `[]` when `nvidia-ml-py` is absent or NVML initialization fails.
  - Added `try/except/finally` protection around NVML init/device reads with `nvmlShutdown()` whenever initialization succeeded; per-metric failures degrade to `None`.
  - Added safe `bytes` GPU-name decoding (`utf-8`, `errors="replace"`) and VRAM conversion from bytes to MiB.
  - Added `collect_snapshot()` to assemble `HardwareSnapshot` from platform label, CPU cores, and NVIDIA GPUs.
  - Added `tests/test_gpu_collector.py` covering missing `pynvml`, device normalization, query/init failures, metric fallbacks, cleanup, and snapshot assembly.
  - Verified `pytest tests/` passes locally (11 tests).

## In Progress

- None.

## Next Up

- Verify editable install and telemetry in a native Windows `.venv`.
- Add the Textual `app.py` / `styles.tcss` UI layer with pause, refresh controls, and clean shutdown.
- Add tests for formatting helpers and collector edge cases as UI needs arise.

## Open Questions

- Should a multi-vendor/LibreHardwareMonitor GPU adapter be added after the NVIDIA path, or remain out of v1 scope?
- Should the initial TUI use a side-by-side table + GPU card layout or add sparkline/history buffers right away?

## Architecture Decisions

- **Windows-first development**: Developing in native Windows before Linux/WSL avoids WSL virtualization quirks around per-core clocks and GPU sensors while keeping the UI decoupled.
- **Explicit snapshot dataclasses & guarded GPU imports**: Isolating `psutil` and optional `nvidia-ml-py` calls in `collector.py` prevents missing drivers or permission errors from crashing Textual rendering.
- **`src/` layout + `pyproject.toml` script entrypoint**: Enables editable installs (`pip install -e .`) and a clean `hw-tui` CLI command.

## Session Notes

- Repository is currently being scoped from WSL, with plans to clone and run the dev loop in Windows PowerShell/Terminal.
- Feature 01a editable install/model checks and Feature 01b/01c collector tests passed in the local Linux `.venv`; Windows `.venv` verification is still pending.
- `pytest` was installed into the local `.venv` for test verification; it is not yet declared in `pyproject.toml`.
- `hw-tui` is registered in the environment, but its `hw_tui.app:main` target will only resolve once the out-of-scope `app.py` is added.
- Linux/WSL backend adapters are deferred until the Windows collector and Textual layout are working.
