# Feature 01c: Guarded NVIDIA GPU Collector

## Overview

Add optional `nvidia-ml-py` GPU polling and snapshot assembly in `src/hw_tui/collector.py` with safe import, runtime, and shutdown guards.

## Scope

### In Scope

- Add `read_nvidia_gpus()` and `collect_snapshot()` in `src/hw_tui/collector.py`.
- Add `tests/test_gpu_collector.py` covering missing `pynvml`, runtime errors, and cleanup.

### Out of Scope

- Non-NVIDIA/LibreHardwareMonitor adapters, Linux/WSL backends, or Textual UI.

## Agent Implementation Instructions

1. Guard `import pynvml` with `try/except ImportError:` and return `[]` if absent.
2. Wrap `nvmlInit()` and device reads in `try/except Exception:`; always call `nvmlShutdown()` in `finally` if initialized.
3. Decode `bytes` names with `utf-8, errors="replace"` and convert VRAM bytes to MiB (`bytes / (1024 * 1024)`).
4. In `tests/test_gpu_collector.py`, verify `[]` on missing module, no escaped exceptions on query failure, and `nvmlShutdown()` on partial init failure.

## Acceptance Criteria

1. `pytest tests/test_gpu_collector.py` passes without an NVIDIA GPU installed.
2. `collect_snapshot()` returns a `HardwareSnapshot` with `gpus=[]` when NVML is unavailable.