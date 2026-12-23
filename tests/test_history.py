"""Unit tests for the bounded in-memory history buffers."""

from __future__ import annotations

import pytest

from hw_tui.history import HistoryBuffer


@pytest.mark.parametrize("capacity", [0, -1, -100])
def test_capacity_must_be_positive(capacity: int) -> None:
    with pytest.raises(ValueError):
        HistoryBuffer(capacity)


def test_empty_buffer_behavior() -> None:
    history = HistoryBuffer(3)

    assert history.capacity == 3
    assert len(history) == 0
    assert history.samples == ()
    assert history.latest is None
    assert list(history) == []


def test_samples_keep_insertion_order() -> None:
    history = HistoryBuffer(4)

    history.append(10.5)
    history.append(20.0)
    history.append(30.25)

    assert list(history) == [10.5, 20.0, 30.25]
    assert history.samples == (10.5, 20.0, 30.25)
    assert len(history) == 3
    assert history.latest == 30.25


def test_oldest_samples_drop_when_capacity_exceeded() -> None:
    history = HistoryBuffer(3)

    for value in (1.0, 2.0, 3.0, 4.0, 5.5):
        history.append(value)

    assert history.samples == (3.0, 4.0, 5.5)
    assert len(history) == 3
    assert history.latest == 5.5
    assert 1.0 not in history.samples
    assert 2.0 not in history.samples


def test_missing_samples_are_preserved_in_order() -> None:
    history = HistoryBuffer(3)

    history.append(42.0)
    history.append(None)
    history.append(65.5)
    history.append(None)

    assert history.samples == (None, 65.5, None)
    assert history.latest is None


def test_clear_removes_all_samples() -> None:
    history = HistoryBuffer(2)
    history.append(1.0)
    history.append(2.0)

    history.clear()

    assert len(history) == 0
    assert history.samples == ()
    assert history.latest is None
