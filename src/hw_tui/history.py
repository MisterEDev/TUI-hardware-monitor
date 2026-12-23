"""Bounded in-memory history buffers for recent telemetry samples."""

from __future__ import annotations

from collections import deque
from collections.abc import Iterator


class HistoryBuffer:
    """Fixed-capacity ring buffer of recent numeric samples, oldest first."""

    def __init__(self, capacity: int) -> None:
        if capacity <= 0:
            raise ValueError("capacity must be greater than 0")
        self._capacity = capacity
        self._samples: deque[float | None] = deque(maxlen=capacity)

    @property
    def capacity(self) -> int:
        """Maximum number of samples retained by the buffer."""

        return self._capacity

    @property
    def samples(self) -> tuple[float | None, ...]:
        """Current samples ordered from oldest to newest."""

        return tuple(self._samples)

    @property
    def latest(self) -> float | None:
        """Most recent sample, or ``None`` when the buffer is empty."""

        return self._samples[-1] if self._samples else None

    def append(self, value: float | None) -> None:
        """Append a sample, automatically evicting the oldest when full."""

        self._samples.append(value)

    def clear(self) -> None:
        """Remove all retained samples."""

        self._samples.clear()

    def __len__(self) -> int:
        return len(self._samples)

    def __iter__(self) -> Iterator[float | None]:
        return iter(self._samples)

    def __repr__(self) -> str:
        return f"HistoryBuffer(capacity={self._capacity}, samples={list(self._samples)!r})"
