# Progress Tracker

Update this file after every meaningful implementation
change.

## Current Phase

- Phase 1 complete: packaging, models, CPU/GPU collectors, live Textual panels, keybindings, and pilot UI tests implemented; Features 03a/03b rolling histories and bar/sparkline readouts implemented; Features 04a/04b export serializers, keybinding, and status feedback implemented; Feature 05a collector protocol and backend registry implemented; Feature 05b opt-in Windows sensor fallback adapter implemented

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
- **Feature 04a: Snapshot & History Export Serializers**
  - Added `src/hw_tui/exporter.py` with `format_snapshot_csv()`, `format_snapshot_jsonl()`, `write_export_file()`, and a structured `ExportError`.
  - CSV rows use a flat `record_type`/`platform` schema for CPU cores and GPUs, encoding unavailable `None` values as empty fields; JSONL emits one record per core/GPU with `null` for unavailable metrics and does not mutate snapshot dataclasses.
  - `write_export_file()` infers CSV/JSONL from `.csv`/`.jsonl`/`.ndjson` suffixes (or accepts an explicit format), writes via a temporary file in the target directory, swaps atomically with `os.replace`, and cleans up temp files on failure.
  - Added `tests/test_exporter.py` covering CSV headers/rows, JSONL schema, empty snapshots, `None`/`null` handling, round-trip parsing, format selection, existing-file replacement, missing directories, and write/replace failure cleanup.
  - Verified `pytest tests/test_exporter.py` passes (12 tests) and full `pytest tests/` passes (47 tests) without hardware dependencies.
- **Feature 04b: Export Keybinding & Status Feedback**
  - Added `Static(id="status_bar")` and TCSS `#status_bar` styling with `$state-success`/`$state-error` tokens, plus an `e` binding (`Export`) on `HardwareMonitorApp`.
  - Added explicit `action_export_snapshot()` that writes a timestamped `exports/hw-snapshot-<timestamp>.csv` (configurable via `export_dir`) for the latest snapshot; only `e` triggers the file write, never timers.
  - Ran directory creation and `write_export_file()` inside a Textual thread worker so disk I/O does not block the event loop; success paths report the saved path in `#status_bar`, while `ExportError` or unexpected failures surface an error message without crashing or locking the app.
  - Added `tests/test_app_export.py` using `tmp_path` and monkeypatched `write_export_file()` covering no timer auto-export, timestamped CSV output/path confirmation, structured/unexpected write failures, error styling, and continued responsiveness/clean quit.
  - Verified `pytest tests/test_app_export.py` passes (4 tests) and full `pytest tests/` passes (51 tests) without hardware dependencies.
- **Fix: Windows per-core frequency fallback**
  - Updated `_read_cpu_frequencies()` in `collector.py` to map available per-core frequencies safely by index and reuse `freqs[0].current` (or aggregate `psutil.cpu_freq().current`) for cores with missing entries, fixing Windows displays where only core 0 showed a clock speed.
  - Added collector tests for single-entry Windows frequency lists and missing first-entry fallback to aggregate frequency.
  - Verified full `pytest tests/` passes (35 tests).
- **Feature 05a: Collector Protocol & Backend Registry**
  - Added `src/hw_tui/backends/base.py` with the narrow `TelemetryBackend` ABC, default no-op readers, and `BackendCapabilities` flags (`supports_per_core_freq`, `gpu_source`).
  - Added `src/hw_tui/backends/__init__.py` with `BackendRegistry`, deterministic registration/selection order, duplicate-name suppression, logged/skipped backend probe and read failures, per-core frequency fallback merging, and normalized GPU-name deduplication that fills only missing `None` metrics.
  - Updated `collector.py` with `PsutilCpuBackend`/`NvidiaGpuBackend`, deterministic `default_backends()`, and optional `backends` argument on `collect_snapshot()` while preserving existing monkeypatch targets and `HardwareSnapshot` as the sole UI contract.
  - Added `tests/test_backend_registry.py` covering capability flags, fallback ordering, duplicate backend registration, error logging without raising, partial snapshots, GPU deduplication/merging, and frequency fallback without fabricating metrics.
  - Verified `pytest tests/test_backend_registry.py` and existing CPU/GPU collector tests pass (22 tests), and full `pytest tests/` passes (60 tests) without hardware dependencies.
- **Feature 05b: Optional Windows Sensor Fallback Adapter**
  - Added `src/hw_tui/backends/windows_sensors.py` with `WindowsSensorBackend`, `WindowsSensorProvider`, `LibreHardwareMonitorProvider`, `SensorGpuReading`, and payload normalization/sanitization.
  - Opt-in is disabled by default via `HW_TUI_ENABLE_WINDOWS_SENSORS` (truthy `1`/`true`/`yes`/`on`) or an explicit `enabled` flag; `default_backends()` only appends the backend when opted in and the backend refuses to probe on non-Windows platforms.
  - Added guarded lazy LibreHardwareMonitor WMI reading (no subprocesses) with GPU hardware filtering, grouped GPU load/VRAM/temperature sensors, provider probe/read exception logging, and `None`/empty fallbacks; never raises from collection.
  - Added optional `source` labeling to frozen `GpuSample` (default `None` preserving 01c/04b behavior) and preserved source labels during registry deduplication/merging.
  - Added `tests/test_windows_sensors.py` covering disabled-by-default/env opt-in, missing WMI/provider fallbacks, malformed payload sanitization, immutability, source labeling, provider failures, fake WMI sensor grouping, and registry merging.
  - Verified `pytest tests/test_windows_sensors.py` passes (16 tests) and full `pytest tests/` passes (76 tests) without Windows privileges or hardware dependencies.

## In Progress

- None.

## Next Up

- Verify editable install and telemetry in a native Windows `.venv`.
- Add tests for formatting helpers and collector edge cases as UI needs arise.

## Open Questions

- Should source labels also be emitted in CSV/JSONL exports, or remain model-only/UI-silent?

## Architecture Decisions

- **Windows-first development**: Developing in native Windows before Linux/WSL avoids WSL virtualization quirks around per-core clocks and GPU sensors while keeping the UI decoupled.
- **Explicit snapshot dataclasses & guarded GPU imports**: Isolating `psutil` and optional `nvidia-ml-py` calls in `collector.py` prevents missing drivers or permission errors from crashing Textual rendering.
- **`src/` layout + `pyproject.toml` script entrypoint**: Enables editable installs (`pip install -e .`) and a clean `hw-tui` CLI command.
- **In-memory ring buffers in app layer**: `HistoryBuffer` keeps recent CPU/GPU samples bounded with `deque(maxlen=capacity)` and stays inside `HardwareMonitorApp`, leaving snapshot dataclasses immutable and avoiding disk persistence.
- **Terminal-safe presentation helpers**: Bar and sparkline strings are produced by pure helpers in `models.py` with clamped values/widths, while semantic color states stay in TCSS classes rather than inline ANSI escapes.
- **Opt-in atomic exports**: Serialization lives in pure `exporter.py` helpers returning strings and never touching snapshot dataclasses; only `write_export_file()` performs I/O, using a same-directory temp file, `os.replace`, temp cleanup, and `ExportError` for UI-level reporting.
- **Threaded user-triggered export in UI**: `e` dispatches directory creation and atomic writing to a Textual thread worker and reports results via `call_from_thread` into `#status_bar`, keeping disk failures from blocking or crashing the event loop.
- **Narrow backend registry**: Primary psutil/NVML readers and future secondary sensor sources implement `TelemetryBackend`; `BackendRegistry` selects/merges in deterministic order, logs and skips failures, deduplicates GPU entries by normalized name while preserving explicit `None` values, and keeps `HardwareSnapshot` as the only collector-to-UI contract.
- **Opt-in Windows sensor fallback**: `WindowsSensorBackend` is enabled only via `HW_TUI_ENABLE_WINDOWS_SENSORS` or explicit flag and Windows platform checks; LibreHardwareMonitor WMI runs behind guarded optional imports with no subprocesses, malformed payloads are sanitized to `None`/skipped, and secondary GPU samples carry `source` labels while default behavior remains unchanged when disabled.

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
- Feature 04a export tests pass with no hardware dependencies; `pytest tests/` now reports 47 passing tests.
- Feature 04b export keybinding/status tests pass with mocked collectors and `tmp_path`; `pytest tests/` now reports 51 passing tests.
- Feature 05a backend protocol/registry tests pass with zero hardware dependencies; `pytest tests/` now reports 60 passing tests.
- Feature 05b Windows sensor fallback tests pass with fake WMI payloads and no Windows privileges; `pytest tests/` now reports 76 passing tests.
- Linux/WSL backend adapters are deferred until the Windows collector and Textual layout are working.
