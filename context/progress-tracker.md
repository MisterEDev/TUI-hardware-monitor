# Progress Tracker

Update this file after every meaningful implementation
change.

## Current Phase

- Phase 1 complete: packaging, models, CPU/GPU collectors, live Textual panels, keybindings, and pilot UI tests implemented; Features 03a/03b rolling histories and bar/sparkline readouts implemented

## Current Goal

- Verify the full `hw-tui` workflow and telemetry in a native Windows `.venv`.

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
- **Feature 02a: Textual App Shell & Theme**
  - Added `src/hw_tui/styles.tcss` with the dark-terminal color tokens (`$bg-base`, `$bg-surface`, `$text-primary`, `$text-muted`, `$accent-primary`, `$border-default`, `$state-success`, `$state-error`) and rounded panel border conventions.
  - Added `src/hw_tui/app.py` with `HardwareMonitorApp`, docked `Header`/`Footer`, empty `#cpu-panel`/`#gpu-panel` horizontal container slots, `q`/`Ctrl+C` quit bindings, and `main()`.
  - Verified headless Textual launch renders the full-screen dark viewport, loads the stylesheet, mounts panels/header/footer, and exits cleanly on `Ctrl+C`.
- **Feature 02b: CPU & GPU Live Panels**
  - Added `DataTable(id="cpu_table")` with `Core`, `Load`, and `Clock` columns using `format_pct`/`format_mhz`; rows refresh in place without duplicating columns.
  - Added `Static(id="gpu_panel")` rendering GPU name, load, VRAM, and temperature via formatting helpers, with explicit no-GPU/unavailable fallbacks.
  - Added `format_temp` to `models.py` for consistent `N/A`/Celsius rendering.
  - Wired `on_mount()` to prime CPU counters once, render an initial snapshot, and schedule a 1.0s `refresh_snapshot` timer.
  - Verified headless renders of populated, repeated, missing-metric, and empty-GPU snapshots plus clean `Ctrl+C` exit; `pytest tests/` still passes (11 tests).
- **Feature 02c: Keybindings & TUI Tests**
  - Added `p` pause/resume that stops collector calls while paused and updates the header status (`LIVE`/`PAUSED` plus current interval).
  - Added `[`/`]` (and hidden `-`/`+` aliases) interval controls clamped to 0.25s–5.0s, replacing the existing timer cleanly on change.
  - Added `tests/test_app.py` using Textual `run_test()` pilot and mocked `prime_cpu_counter`/`collect_snapshot` covering initial render, pause/resume call suppression, interval bounds, and clean `q` shutdown.
  - Verified `pytest tests/test_app.py` passes (4 tests) and full `pytest tests/` passes (15 tests).
- **Feature 03a: Rolling CPU & GPU History Buffers**
  - Added `src/hw_tui/history.py` with a validated `HistoryBuffer` backed by `collections.deque(maxlen=capacity)`, exposing ordered samples, latest value, append/clear, and capacity checks.
  - Wired `HardwareMonitorApp` to record aggregate and per-core CPU load plus per-GPU load/temperature into in-memory histories on non-paused ticks; added `clear_history()` for a clean reset.
  - Added `tests/test_history.py` covering capacity validation, ordering, eviction, `None` samples, empty-buffer behavior, and clearing; added an app integration test verifying paused ticks do not record history.
  - Verified `pytest tests/test_history.py` passes without hardware dependencies and full `pytest tests/` passes (24 tests).
- **Feature 03b: Utilization Bars & Sparkline Readouts**
  - Added terminal-safe `format_bar()` and `format_sparkline()` helpers in `models.py` using `█`/`░` and `▁▂▃▄▅▆▇█`, with value clamping to `[0.0, 100.0]`, `N/A` handling, missing-sample gaps, and width clamping.
  - Added a compact `Bar` column to `#cpu_table` and load/temperature bar and sparkline summaries to `#gpu_panel`, sourced from the Feature 03a histories.
  - Added semantic `state-success`, `state-accent`, and `state-error` TCSS classes and applied them to CPU/GPU panels based on utilization thresholds without inline ANSI escapes.
  - Added `tests/test_bars.py` covering 0%, 100%, `None`/`N/A`, clamping, narrow/zero widths, ordering, and missing samples; added an 80x24 16-core render test confirming no horizontal clipping.
  - Verified `pytest tests/test_bars.py` passes (8 tests) and full `pytest tests/` passes (33 tests).
- **Fix: Windows per-core frequency fallback**
  - Updated `_read_cpu_frequencies()` in `collector.py` to map available per-core frequencies safely by index and reuse `freqs[0].current` (or aggregate `psutil.cpu_freq().current`) for cores with missing entries, fixing Windows displays where only core 0 showed a clock speed.
  - Added collector tests for single-entry Windows frequency lists and missing first-entry fallback to aggregate frequency.
  - Verified full `pytest tests/` passes (35 tests).

## In Progress

- None.

## Next Up

- Verify editable install and telemetry in a native Windows `.venv`.
- Add tests for formatting helpers and collector edge cases as UI needs arise.
- Consider optional snapshot/CSV/JSONL export after v1 verification.

## Open Questions

- Should a multi-vendor/LibreHardwareMonitor GPU adapter be added after the NVIDIA path, or remain out of v1 scope?

## Architecture Decisions

- **Windows-first development**: Developing in native Windows before Linux/WSL avoids WSL virtualization quirks around per-core clocks and GPU sensors while keeping the UI decoupled.
- **Explicit snapshot dataclasses & guarded GPU imports**: Isolating `psutil` and optional `nvidia-ml-py` calls in `collector.py` prevents missing drivers or permission errors from crashing Textual rendering.
- **`src/` layout + `pyproject.toml` script entrypoint**: Enables editable installs (`pip install -e .`) and a clean `hw-tui` CLI command.
- **In-memory ring buffers in app layer**: `HistoryBuffer` keeps recent CPU/GPU samples bounded with `deque(maxlen=capacity)` and stays inside `HardwareMonitorApp`, leaving snapshot dataclasses immutable and avoiding disk persistence.
- **Terminal-safe presentation helpers**: Bar and sparkline strings are produced by pure helpers in `models.py` with clamped values/widths, while semantic color states stay in TCSS classes rather than inline ANSI escapes.

## Session Notes

- Repository is currently being scoped from WSL, with plans to clone and run the dev loop in Windows PowerShell/Terminal.
- Feature 01a editable install/model checks and Feature 01b/01c collector tests passed in the local Linux `.venv`; Windows `.venv` verification is still pending.
- `pytest` was installed into the local `.venv` for test verification; it is not yet declared in `pyproject.toml`.
- `hw-tui` is registered in the environment and its `hw_tui.app:main` entrypoint now resolves to the Textual shell.
- Feature 02b verified with headless Textual snapshots (populated, repeated ticks, missing GPU metrics, empty GPU list) and existing collector tests.
- Feature 02c pilot tests pass entirely with mocked collectors; `pytest tests/` now reports 15 passing tests.
- Feature 03a history tests require no hardware access; `pytest tests/` now reports 24 passing tests.
- Feature 03b bar/sparkline helper tests pass with no hardware access, and the 16-core headless render fits an 80x24 pane without horizontal clipping; `pytest tests/` now reports 33 passing tests.
- Windows testing revealed only core 0 showed a clock speed; fixed by reusing the single per-core/aggregate frequency for missing core entries. `pytest tests/` now reports 35 passing tests.
- Linux/WSL backend adapters are deferred until the Windows collector and Textual layout are working.
