# Feature 06a: Linux & WSL Detection + CPU Backend

## Overview

Add environment detection for native Linux vs. WSL2 and implement a non-blocking Linux CPU backend using `/proc/cpuinfo` and `sysfs` frequency files where `psutil` falls short.

## Scope

### In Scope

- Add `src/hw_tui/backends/linux.py` implementing `TelemetryBackend` for Linux/WSL CPU reads.
- Detect WSL2 cleanly (e.g., `"microsoft"` in `/proc/version` or `WSL_DISTRO_NAME`) and surface it in `HardwareSnapshot.platform_label`.
- Register the Linux backend in `src/hw_tui/backends/` so `collector.py` selects it automatically on non-Windows platforms.
- Add `tests/test_linux_backend.py` using `monkeypatch` and fake `/proc`/`sysfs` payloads.

### Out of Scope

- WSL2 GPU passthrough checks (`06b`), macOS/Darwin backends, or Textual UI changes.

## Agent Implementation Instructions

1. Keep `src/hw_tui/app.py` and `models.py` free of OS checks; route platform differences solely through `backends/`.
2. Read `scaling_cur_freq` (kHz) from `/sys/devices/system/cpu/cpu*/cpufreq/` when available, converting to MHz (`khz / 1000.0`). Fall back to `psutil.cpu_freq()` and then `None`.
3. Wrap all file reads in `try/except OSError:` so restricted containers or missing `sysfs` nodes never raise.
4. Keep Windows behavior completely unchanged.

## Acceptance Criteria

1. `python -m pytest tests/test_linux_backend.py` passes on Windows and Linux without reading live `/proc` files.
2. `platform_label` distinguishes between `Windows`, `Linux`, and `WSL`.