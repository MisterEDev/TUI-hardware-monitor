# Feature 06b: WSL GPU Fallback & Cross-Platform Verification

## Overview

Ensure NVIDIA GPU polling works gracefully under WSL2 (where NVML paths and `nvidia-smi` behavior can differ from native Windows/Linux) and finalize cross-platform test coverage and README install instructions.

## Scope

### In Scope

- Extend `src/hw_tui/backends/linux.py` (or GPU helper) to probe `nvidia-ml-py` first, with an optional guarded `nvidia-smi` CSV fallback if NVML fails under WSL2.
- Update `README.md` (if present) with concise Windows, Linux, and WSL install/run commands.
- Add `tests/test_wsl_gpu.py` covering NVML failure -> `nvidia-smi` fallback, missing binary, and malformed output.

### Out of Scope

- ROCm/AMD/Intel Linux GPU drivers, Docker GPU manifests, or new TUI panels.

## Agent Implementation Instructions

1. Pass explicit timeout (`timeout=1.0`) and `shell=False` to any `subprocess.run()` call for `nvidia-smi`; never block the Textual event loop indefinitely.
2. Parse `nvidia-smi --query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu --format=csv,noheader,nounits` defensively, returning `None` for `[N/A]` or unparseable fields.
3. Preserve `GpuSample` immutability and return `[]` if neither NVML nor `nvidia-smi` is available.

## Acceptance Criteria

1. `python -m pytest tests/test_wsl_gpu.py` passes with zero GPU hardware or `nvidia-smi` binary installed.
2. Full suite (`python -m pytest`) passes across all collector, history, bar, exporter, backend, and TUI tests.