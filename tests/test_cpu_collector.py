"""Unit tests for the non-blocking CPU collector."""

from __future__ import annotations

from types import SimpleNamespace

from hw_tui import collector
from hw_tui.models import CoreSample


def test_prime_cpu_counter_uses_non_blocking_percpu_call(monkeypatch) -> None:
    calls: list[tuple[float | None, bool]] = []

    def fake_cpu_percent(*, interval=None, percpu=False):
        calls.append((interval, percpu))
        return [0.0]

    monkeypatch.setattr(collector.psutil, "cpu_percent", fake_cpu_percent)

    collector.prime_cpu_counter()

    assert calls == [(None, True)]


def test_read_cpu_cores_returns_samples_with_matching_frequencies(monkeypatch) -> None:
    calls: list[tuple[float | None, bool]] = []

    def fake_cpu_percent(*, interval=None, percpu=False):
        calls.append((interval, percpu))
        return [12.5, 50.0]

    def fake_cpu_freq(*, percpu=False):
        assert percpu is True
        return [
            SimpleNamespace(current=1800.0),
            SimpleNamespace(current=2400.0),
        ]

    monkeypatch.setattr(collector.psutil, "cpu_percent", fake_cpu_percent)
    monkeypatch.setattr(collector.psutil, "cpu_freq", fake_cpu_freq)

    result = collector.read_cpu_cores()

    assert calls == [(None, True)]
    assert result == [
        CoreSample(core=0, load_pct=12.5, freq_mhz=1800.0),
        CoreSample(core=1, load_pct=50.0, freq_mhz=2400.0),
    ]


def test_read_cpu_cores_handles_short_and_missing_frequency_lists(monkeypatch) -> None:
    monkeypatch.setattr(
        collector.psutil,
        "cpu_percent",
        lambda *, interval=None, percpu=False: [1.0, 2.0, 3.0],
    )
    monkeypatch.setattr(
        collector.psutil,
        "cpu_freq",
        lambda *, percpu=False: [SimpleNamespace(current=3000.0)],
    )

    result = collector.read_cpu_cores()

    assert [sample.freq_mhz for sample in result] == [3000.0, 3000.0, 3000.0]

    monkeypatch.setattr(collector.psutil, "cpu_freq", lambda *, percpu=False: [])

    result = collector.read_cpu_cores()

    assert [sample.freq_mhz for sample in result] == [None, None, None]


def test_read_cpu_cores_reuses_single_frequency_when_windows_returns_one(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        collector.psutil,
        "cpu_percent",
        lambda *, interval=None, percpu=False: [10.0, 20.0, 30.0, 40.0],
    )
    monkeypatch.setattr(
        collector.psutil,
        "cpu_freq",
        lambda *, percpu=False: [SimpleNamespace(current=3600.0)],
    )

    result = collector.read_cpu_cores()

    assert [sample.freq_mhz for sample in result] == [3600.0] * 4


def test_read_cpu_cores_uses_aggregate_when_first_per_core_frequency_is_missing(
    monkeypatch,
) -> None:
    def fake_cpu_freq(*, percpu=False):
        if percpu:
            return [SimpleNamespace(current=None)]
        return SimpleNamespace(current=2800.0)

    monkeypatch.setattr(
        collector.psutil,
        "cpu_percent",
        lambda *, interval=None, percpu=False: [10.0, 20.0, 30.0],
    )
    monkeypatch.setattr(collector.psutil, "cpu_freq", fake_cpu_freq)

    result = collector.read_cpu_cores()

    assert [sample.freq_mhz for sample in result] == [2800.0] * 3


def test_read_cpu_cores_falls_back_to_aggregate_frequency(monkeypatch) -> None:
    monkeypatch.setattr(
        collector.psutil,
        "cpu_percent",
        lambda *, interval=None, percpu=False: [10.0, 20.0],
    )

    def fake_cpu_freq(*, percpu=False):
        if percpu:
            raise NotImplementedError
        return SimpleNamespace(current=2650.0)

    monkeypatch.setattr(collector.psutil, "cpu_freq", fake_cpu_freq)

    result = collector.read_cpu_cores()

    assert result == [
        CoreSample(core=0, load_pct=10.0, freq_mhz=2650.0),
        CoreSample(core=1, load_pct=20.0, freq_mhz=2650.0),
    ]


def test_read_cpu_cores_uses_none_when_all_frequency_queries_fail(monkeypatch) -> None:
    monkeypatch.setattr(
        collector.psutil,
        "cpu_percent",
        lambda *, interval=None, percpu=False: [5.0, 15.0],
    )

    def always_not_implemented(*, percpu=False):
        raise NotImplementedError

    monkeypatch.setattr(collector.psutil, "cpu_freq", always_not_implemented)

    result = collector.read_cpu_cores()

    assert result == [
        CoreSample(core=0, load_pct=5.0, freq_mhz=None),
        CoreSample(core=1, load_pct=15.0, freq_mhz=None),
    ]
