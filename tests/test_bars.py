"""Unit tests for terminal utilization bars and sparkline helpers."""

from __future__ import annotations

from hw_tui.models import NA, format_bar, format_sparkline


def test_bar_uses_full_width_at_zero_and_hundred_percent() -> None:
    assert format_bar(0.0, width=10) == "░" * 10
    assert format_bar(100.0, width=10) == "█" * 10


def test_bar_partial_fill_preserves_width() -> None:
    bar = format_bar(50.0, width=10)

    assert bar == "█████░░░░░"
    assert len(bar) == 10


def test_bar_clamps_values_outside_percentage_range() -> None:
    assert format_bar(-25.0, width=6) == "░" * 6
    assert format_bar(250.0, width=6) == "█" * 6


def test_bar_returns_na_for_missing_value() -> None:
    assert format_bar(None, width=8) == NA


def test_bar_clamps_narrow_and_zero_widths() -> None:
    assert format_bar(50.0, width=1) == "█"
    assert len(format_bar(50.0, width=2)) == 2
    assert format_bar(50.0, width=0) == ""
    assert format_bar(50.0, width=-5) == ""


def test_sparkline_renders_low_to_high_glyphs() -> None:
    assert format_sparkline([]) == NA
    assert format_sparkline([None, None]) == NA
    assert format_sparkline([0.0]) == "▁"
    assert format_sparkline([50.0]) == "▅"
    assert format_sparkline([100.0]) == "█"


def test_sparkline_preserves_order_clamps_values_and_width() -> None:
    assert format_sparkline([0.0, 50.0, 100.0]) == "▁▅█"
    assert format_sparkline([-10.0, 120.0, 250.0]) == "▁██"
    assert format_sparkline([10.0, 20.0, 30.0, 40.0], width=2) == "▃▄"
    assert format_sparkline([10.0, 20.0], width=0) == ""
    assert format_sparkline([10.0, 20.0], width=-1) == ""


def test_sparkline_keeps_gaps_for_missing_samples() -> None:
    assert format_sparkline([50.0, None, 100.0]) == "▅ █"
