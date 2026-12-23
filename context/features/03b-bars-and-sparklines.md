# Feature 03b: Utilization Bars & Sparkline Readouts

## Overview

Render compact terminal bar meters and trend sparklines for CPU load and GPU utilization/temperature using `UI Context` tokens.

## Scope

### In Scope

- Add a small presentation helper in `src/hw_tui/models.py` (or `widgets.py`) for ASCII/block bars (`█`, `░`) and sparkline strings.
- Display a compact bar/sparkline column or summary in `#cpu_table` and `#gpu_panel`.
- Add `tests/test_bars.py` covering `0%`, `100%`, `None`/`N/A`, and narrow-width clamping.

### Out of Scope

- Export commands, multi-vendor GPU drivers, or Linux/WSL backend routing.

## Agent Implementation Instructions

1. Keep glyphs strictly terminal-safe (`█`, `░`, spark blocks, `N/A`) with no external icon dependencies.
2. Clamp values to `[0.0, 100.0]` before computing bar fill so spikes never overflow columns.
3. Apply semantic color states (`--state-success`, `--accent-primary`, `--state-error`) via TCSS classes rather than inline ANSI escapes.

## Acceptance Criteria

1. `python -m pytest tests/test_bars.py` passes.
2. `hw-tui` renders bars and GPU trends at 16 cores without horizontal clipping in a standard terminal pane.