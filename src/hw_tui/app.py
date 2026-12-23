"""Textual application shell for hw-tui."""

from __future__ import annotations

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal
from textual.timer import Timer
from textual.widgets import DataTable, Footer, Header, Static

from .collector import collect_snapshot, prime_cpu_counter
from .models import CoreSample, GpuSample, format_mhz, format_pct, format_temp, format_vram

DEFAULT_REFRESH_INTERVAL = 1.0
MIN_REFRESH_INTERVAL = 0.25
MAX_REFRESH_INTERVAL = 5.0
REFRESH_INTERVAL_STEP = 0.25


class HardwareMonitorApp(App[None]):
    """Live CPU/GPU monitor rendered in a dark terminal workspace."""

    CSS_PATH = "styles.tcss"
    TITLE = "hw-tui"
    SUB_TITLE = "Hardware Monitor"
    BINDINGS = [
        Binding("q", "quit", "Quit"),
        Binding("ctrl+c", "quit", "Quit", show=False, priority=True),
        Binding("p", "toggle_pause", "Pause"),
        Binding("left_square_bracket", "decrease_interval", "Faster"),
        Binding("right_square_bracket", "increase_interval", "Slower"),
        Binding("minus", "decrease_interval", show=False),
        Binding("plus", "increase_interval", show=False),
    ]

    def __init__(self) -> None:
        super().__init__()
        self.refresh_interval = DEFAULT_REFRESH_INTERVAL
        self.paused = False
        self._refresh_timer: Timer | None = None

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Horizontal(id="dashboard"):
            with Container(id="cpu-panel"):
                yield DataTable(id="cpu_table")
            yield Static("Collecting GPU telemetry...", id="gpu_panel")
        yield Footer()

    def on_mount(self) -> None:
        table = self.query_one("#cpu_table", DataTable)
        table.add_columns("Core", "Load", "Clock")
        prime_cpu_counter()
        self.refresh_snapshot()
        self._schedule_refresh()
        self._update_status()

    def refresh_snapshot(self) -> None:
        """Collect a snapshot and render it into the CPU and GPU panels."""

        if self.paused:
            return
        snapshot = collect_snapshot()
        self._render_cpu(snapshot.cores)
        self._render_gpu(snapshot.gpus)

    def action_toggle_pause(self) -> None:
        """Pause or resume snapshot polling."""

        self.paused = not self.paused
        if self.paused:
            self._stop_refresh_timer()
        else:
            self.refresh_snapshot()
            self._schedule_refresh()
        self._update_status()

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

    def _render_cpu(self, cores: list[CoreSample]) -> None:
        table = self.query_one("#cpu_table", DataTable)
        table.clear()
        if cores:
            table.add_rows(
                [
                    (str(core.core), format_pct(core.load_pct), format_mhz(core.freq_mhz))
                    for core in cores
                ]
            )

    def _render_gpu(self, gpus: list[GpuSample]) -> None:
        panel = self.query_one("#gpu_panel", Static)
        if not gpus:
            panel.update("No GPU telemetry available.")
            return

        blocks: list[str] = []
        for index, gpu in enumerate(gpus):
            blocks.append(
                "\n".join(
                    [
                        f"GPU {index}: {gpu.name}",
                        f"Load: {format_pct(gpu.load_pct)}",
                        f"VRAM: {format_vram(gpu.mem_used_mb, gpu.mem_total_mb)}",
                        f"Temp: {format_temp(gpu.temp_c)}",
                    ]
                )
            )
        panel.update("\n\n".join(blocks))


def main() -> None:
    """Run the hw-tui Textual application."""
    HardwareMonitorApp().run()


if __name__ == "__main__":
    main()
