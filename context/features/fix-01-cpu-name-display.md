# Fix 01: Display CPU Model Name

## Overview

Add `cpu_name` to `HardwareSnapshot`, resolve the CPU model string in the collector/backend layer (Windows, Linux, and WSL), and display it on the CPU panel border title in `hw-tui`.

## Scope

### In Scope

- Add optional `cpu_name: str | None = None` to `HardwareSnapshot` in `src/hw_tui/models.py`.
- Add a cached `read_cpu_name()` helper in `src/hw_tui/collector.py` and/or backend modules (`backends/linux.py`, default Windows fallback).
- Update `src/hw_tui/app.py` to set `#cpu-panel`'s `border_title` to the resolved CPU name and core count.
- Add unit tests in `tests/test_cpu_name.py` covering Windows, Linux/WSL `/proc/cpuinfo`, and fallback `None` behavior.

### Out of Scope

- Changing `CoreSample` or `GpuSample` schemas.
- Adding blocking subprocess calls to the 1-second polling loop.
- Redesigning `styles.tcss` or exporter file layouts.

## Agent Implementation Instructions

1. **Model (`src/hw_tui/models.py`):**
   - Add `cpu_name: str | None = None` as the last field on `HardwareSnapshot` with a default of `None` so existing callers and tests stay backward-compatible.

2. **Collection (`src/hw_tui/collector.py` / `src/hw_tui/backends/`):**
   - Resolve `cpu_name` **once** (cache via `@functools.lru_cache(maxsize=1)` or module-level state) so polling ticks never incur repeated file/env/subprocess overhead.
   - **Windows:** Read `os.environ.get("PROCESSOR_IDENTIFIER")` or `platform.processor()`, falling back to `None`.
   - **Linux / WSL:** Read the first `model name` line from `/proc/cpuinfo` inside `try/except OSError:`, falling back to `platform.processor()` or `None`.
   - Strip extra whitespace; convert empty strings to `None`.

3. **UI (`src/hw_tui/app.py`):**
   - In `refresh_metrics()` (or when updating `#cpu-panel`), set:
     ```python
     cpu_label = snapshot.cpu_name or "CPU"
     self.query_one("#cpu-panel").border_title = f"{cpu_label} ({len(snapshot.cores)} cores)"
     ```

4. **Tests (`tests/test_cpu_name.py`):**
   - Verify `HardwareSnapshot` still instantiates without passing `cpu_name`.
   - Test Linux/WSL `/proc/cpuinfo` parsing, Windows env/platform fallback, and `None` fallback when both are unavailable.

## Acceptance Criteria

1. `python -m pytest` passes with zero regressions across all existing tests plus `tests/test_cpu_name.py`.
2. Running `hw-tui` displays the CPU model string and core count in the `#cpu-panel` border title (or `CPU (16 cores)` if unavailable).