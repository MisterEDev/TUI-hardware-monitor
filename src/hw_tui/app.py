"""Textual application shell for hw-tui."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal
from textual.timer import Timer
from textual.widget import Widget
from textual.widgets import DataTable, Footer, Header, Static

from .collector import collect_snapshot, prime_cpu_counter
from .exporter import write_export_file
from .history import HistoryBuffer
from .models import (
    CoreSample,
    GpuSample,
    HardwareSnapshot,
    format_bar,
    format_mhz,
    format_pct,
    format_sparkline,
    format_temp,
    format_vram,
)

DEFAULT_REFRESH_INTERVAL = 1.0
MIN_REFRESH_INTERVAL = 0.25
MAX_REFRESH_INTERVAL = 5.0
REFRESH_INTERVAL_STEP = 0.25
DEFAULT_HISTORY_CAPACITY = 120
DEFAULT_EXPORT_DIR = Path("exports")
EXPORT_FORMAT = "csv"
CPU_BAR_WIDTH = 6
GPU_BAR_WIDTH = 8
GPU_LOAD_SPARKLINE_WIDTH = 12
GPU_TEMP_SPARKLINE_WIDTH = 10
STATE_CLASSES = ("state-success", "state-accent", "state-error")


class HardwareMonitorApp(App[None]):
    """Live CPU/GPU monitor rendered in a dark terminal workspace."""

    CSS_PATH = "styles.tcss"
    TITLE = "hw-tui"
    SUB_TITLE = "Hardware Monitor"
    BINDINGS = [
        Binding("q", "quit", "Quit"),
        Binding("ctrl+c", "quit", "Quit", show=False, priority=True),
        Binding("p", "toggle_pause", "Pause"),
        Binding("e", "export_snapshot", "Export"),
        Binding("left_square_bracket", "decrease_interval", "Faster"),
        Binding("right_square_bracket", "increase_interval", "Slower"),
        Binding("minus", "decrease_interval", show=False),
        Binding("plus", "increase_interval", show=False),
    ]

    def __init__(
        self,
        *,
        history_capacity: int = DEFAULT_HISTORY_CAPACITY,
        export_dir: str | Path = DEFAULT_EXPORT_DIR,
    ) -> None:
        super().__init__()
        self.refresh_interval = DEFAULT_REFRESH_INTERVAL
        self.paused = False
        self.history_capacity = history_capacity
        self.export_dir = Path(export_dir)
        self.latest_snapshot: HardwareSnapshot | None = None
        self.cpu_load_history = HistoryBuffer(history_capacity)
        self.cpu_core_load_history: dict[int, HistoryBuffer] = {}
        self.gpu_load_history: dict[int, HistoryBuffer] = {}
        self.gpu_temp_history: dict[int, HistoryBuffer] = {}
        self._refresh_timer: Timer | None = None

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Horizontal(id="dashboard"):
            with Container(id="cpu-panel"):
                yield DataTable(id="cpu_table")
            yield Static(id="gpu_panel")
        yield Static(
            "Ready · press e to export a snapshot", id="status_bar"
        )
        yield Footer()

    def on_mount(self) -> None:
        table = self.query_one("#cpu_table", DataTable)
        table.add_columns("Core", "Load", "Bar", "Clock")
        prime_cpu_counter()
        self.refresh_snapshot()
        self._schedule_refresh()
        self._update_status()

    def refresh_snapshot(self) -> None:
        """Collect a snapshot and render it into the CPU and GPU panels."""

        if self.paused:
            return
        snapshot = collect_snapshot()
        self.latest_snapshot = snapshot
        self._record_history(snapshot)
        self._render_cpu(snapshot.cores, snapshot.cpu_name)
        self._render_gpu(snapshot.gpus)

    def clear_history(self) -> None:
        """Reset all in-memory telemetry history buffers."""

        self.cpu_load_history.clear()
        self.cpu_core_load_history.clear()
        self.gpu_load_history.clear()
        self.gpu_temp_history.clear()

    def action_toggle_pause(self) -> None:
        """Pause or resume snapshot polling."""

        self.paused = not self.paused
        if self.paused:
            self._stop_refresh_timer()
        else:
            self.refresh_snapshot()
            self._schedule_refresh()
        self._update_status()

    def action_export_snapshot(self) -> None:
        """Export the most recent snapshot without blocking the UI thread."""

        snapshot = self.latest_snapshot
        if snapshot is None:
            self._set_export_status(
                "Export failed: no snapshot available", "state-error"
            )
            return
        target = self._next_export_path()
        self._set_export_status(f"Exporting snapshot to {target}…", None)
        self._export_snapshot_worker(snapshot, target)

    def action_decrease_interval(self) -> None:
        """Speed up polling without going below the minimum interval."""

        self._set_refresh_interval(self.refresh_interval - REFRESH_INTERVAL_STEP)

    def action_increase_interval(self) -> None:
        """Slow down polling without exceeding the maximum interval."""

        self._set_refresh_interval(self.refresh_interval + REFRESH_INTERVAL_STEP)

    def _set_refresh_interval(self, interval: float) -> None:
        clamped = max(MIN_REFRESH_INTERVAL, min(MAX_REFRESH_INTERVAL, interval))
        clamped = round(clamped, 2)
        if clamped == self.refresh_interval:
            return
        self.refresh_interval = clamped
        self._schedule_refresh()
        self._update_status()

    def _schedule_refresh(self) -> None:
        if self._refresh_timer is not None:
            self._refresh_timer.stop()
            self._refresh_timer = None
        if not self.paused:
            self._refresh_timer = self.set_interval(
                self.refresh_interval, self.refresh_snapshot
            )

    def _stop_refresh_timer(self) -> None:
        if self._refresh_timer is not None:
            self._refresh_timer.stop()
            self._refresh_timer = None

    def _update_status(self) -> None:
        state = "PAUSED" if self.paused else "LIVE"
        self.sub_title = f"Hardware Monitor · {state} · {self.refresh_interval:.2f}s"

    def _next_export_path(self) -> Path:
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        return self.export_dir / f"hw-snapshot-{timestamp}.{EXPORT_FORMAT}"

    @work(thread=True, group="export")
    def _export_snapshot_worker(self, snapshot: HardwareSnapshot, target: Path) -> None:
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            saved_path = write_export_file(target, snapshot) or target
        except Exception as exc:
            self.call_from_thread(
                self._set_export_status,
                f"Export failed: {exc}",
                "state-error",
            )
            return
        self.call_from_thread(
            self._set_export_status,
            f"Saved snapshot to {saved_path}",
            "state-success",
        )

    def _set_export_status(self, message: str, state: str | None) -> None:
        status = self.query_one("#status_bar", Static)
        status.update(message)
        self._apply_state_class(status, state)

    def _record_history(self, snapshot: HardwareSnapshot) -> None:
        """Record one non-paused snapshot into the in-memory ring buffers."""

        if self.paused:
            return
        if snapshot.cores:
            average_load = sum(core.load_pct for core in snapshot.cores) / len(
                snapshot.cores
            )
            self.cpu_load_history.append(average_load)
            for core in snapshot.cores:
                self._history_for(self.cpu_core_load_history, core.core).append(
                    core.load_pct
                )
        for index, gpu in enumerate(snapshot.gpus):
            self._history_for(self.gpu_load_history, index).append(gpu.load_pct)
            self._history_for(self.gpu_temp_history, index).append(gpu.temp_c)

    def _history_for(
        self, histories: dict[int, HistoryBuffer], key: int
    ) -> HistoryBuffer:
        history = histories.get(key)
        if history is None:
            history = HistoryBuffer(self.history_capacity)
            histories[key] = history
        return history

    def _render_cpu(
        self, cores: list[CoreSample], cpu_name: str | None = None
    ) -> None:
        table = self.query_one("#cpu_table", DataTable)
        panel = self.query_one("#cpu-panel", Container)
        cpu_label = cpu_name or "CPU"
        panel.border_title = f"{cpu_label} ({len(cores)} cores)"
        average_load = (
            sum(core.load_pct for core in cores) / len(cores) if cores else None
        )
        state = _semantic_state(average_load)
        self._apply_state_class(panel, state)
        self._apply_state_class(table, state)
        table.clear()
        if cores:
            table.add_rows(
                [
                    (
                        str(core.core),
                        format_pct(core.load_pct),
                        format_bar(core.load_pct, CPU_BAR_WIDTH),
                        format_mhz(core.freq_mhz),
                    )
                    for core in cores
                ]
            )

    def _render_gpu(self, gpus: list[GpuSample]) -> None:
        panel = self.query_one("#gpu_panel", Static)
        if not gpus:
            panel.update("No GPU telemetry available.")
            self._apply_state_class(panel, None)
            return

        metrics = [
            metric
            for gpu in gpus
            for metric in (gpu.load_pct, gpu.temp_c)
            if metric is not None
        ]
        self._apply_state_class(
            panel, _semantic_state(max(metrics) if metrics else None)
        )

        blocks: list[str] = []
        for index, gpu in enumerate(gpus):
            load_history = self.gpu_load_history.get(index)
            temp_history = self.gpu_temp_history.get(index)
            load_samples = load_history.samples if load_history is not None else ()
            temp_samples = temp_history.samples if temp_history is not None else ()
            blocks.append(
                "\n".join(
                    [
                        f"GPU {index}: {gpu.name}",
                        f"Load: {format_pct(gpu.load_pct)} "
                        f"{format_bar(gpu.load_pct, GPU_BAR_WIDTH)}",
                        f"Trend: "
                        f"{format_sparkline(load_samples, GPU_LOAD_SPARKLINE_WIDTH)}",
                        f"VRAM: {format_vram(gpu.mem_used_mb, gpu.mem_total_mb)}",
                        f"Temp: {format_temp(gpu.temp_c)} "
                        f"{format_bar(gpu.temp_c, GPU_BAR_WIDTH)}",
                        "Temp trend: "
                        f"{format_sparkline(temp_samples, GPU_TEMP_SPARKLINE_WIDTH)}",
                    ]
                )
            )
        panel.update("\n\n".join(blocks))

    def _apply_state_class(self, widget: Widget, state: str | None) -> None:
        for class_name in STATE_CLASSES:
            widget.remove_class(class_name)
        if state is not None:
            widget.add_class(state)


def _semantic_state(value: float | None) -> str | None:
    if value is None:
        return None
    if value >= 85.0:
        return "state-error"
    if value >= 60.0:
        return "state-accent"
    return "state-success"


def main() -> None:
    """Run the hw-tui Textual application."""
    HardwareMonitorApp().run()


if __name__ == "__main__":
    main()
