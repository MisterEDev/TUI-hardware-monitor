"""Snapshot export serializers and atomic file-writing helpers."""

from __future__ import annotations

import csv
import io
import json
import os
import tempfile
from pathlib import Path

from .models import HardwareSnapshot

CSV_COLUMNS = (
    "record_type",
    "platform",
    "core",
    "load_pct",
    "freq_mhz",
    "gpu_index",
    "gpu_name",
    "mem_used_mb",
    "mem_total_mb",
    "temp_c",
)


class ExportError(Exception):
    """Structured error raised when a snapshot export cannot be written."""

    def __init__(
        self,
        message: str,
        *,
        path: Path | None = None,
        cause: BaseException | None = None,
    ) -> None:
        super().__init__(message)
        self.path = path
        self.cause = cause


def format_snapshot_csv(snapshot: HardwareSnapshot) -> str:
    """Serialize a snapshot as flat CSV rows for CPU cores and GPUs.

    Unavailable (``None``) metrics are written as empty fields. Values are
    formatted without mutating the snapshot dataclasses.
    """

    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(CSV_COLUMNS)

    for core in snapshot.cores:
        writer.writerow(
            (
                "cpu",
                snapshot.platform_label,
                core.core,
                _csv_value(core.load_pct),
                _csv_value(core.freq_mhz),
                "",
                "",
                "",
                "",
                "",
            )
        )

    for index, gpu in enumerate(snapshot.gpus):
        writer.writerow(
            (
                "gpu",
                snapshot.platform_label,
                "",
                _csv_value(gpu.load_pct),
                "",
                index,
                gpu.name,
                _csv_value(gpu.mem_used_mb),
                _csv_value(gpu.mem_total_mb),
                _csv_value(gpu.temp_c),
            )
        )

    return output.getvalue()


def format_snapshot_jsonl(snapshot: HardwareSnapshot) -> str:
    """Serialize a snapshot as newline-delimited JSON records.

    Each CPU core and GPU becomes one JSON object per line; unavailable
    (``None``) metrics are encoded as JSON ``null``.
    """

    records: list[str] = []
    for core in snapshot.cores:
        records.append(
            json.dumps(
                {
                    "record_type": "cpu",
                    "platform": snapshot.platform_label,
                    "core": core.core,
                    "load_pct": core.load_pct,
                    "freq_mhz": core.freq_mhz,
                },
                ensure_ascii=False,
            )
        )

    for index, gpu in enumerate(snapshot.gpus):
        records.append(
            json.dumps(
                {
                    "record_type": "gpu",
                    "platform": snapshot.platform_label,
                    "gpu_index": index,
                    "name": gpu.name,
                    "load_pct": gpu.load_pct,
                    "mem_used_mb": gpu.mem_used_mb,
                    "mem_total_mb": gpu.mem_total_mb,
                    "temp_c": gpu.temp_c,
                },
                ensure_ascii=False,
            )
        )

    if not records:
        return ""
    return "\n".join(records) + "\n"


def write_export_file(
    path: str | os.PathLike[str],
    snapshot: HardwareSnapshot,
    format: str | None = None,
) -> Path:
    """Serialize a snapshot and atomically write it to ``path``.

    The export format is taken from ``format`` (``"csv"`` or ``"jsonl"``),
    falling back to the filename suffix (``.csv`` or ``.jsonl``/``.ndjson``).
    Writes go to a temporary file in the target directory and are swapped into
    place with ``os.replace``. Failures raise :class:`ExportError` and leave
    no temporary file behind.
    """

    target = Path(path).expanduser()
    try:
        export_format = _resolve_format(target, format)
        if export_format == "csv":
            content = format_snapshot_csv(snapshot)
        else:
            content = format_snapshot_jsonl(snapshot)
        _write_atomic(target, content)
    except ExportError:
        raise
    except Exception as exc:
        raise ExportError(
            f"Could not export snapshot to {target}: {exc}",
            path=target,
            cause=exc,
        ) from exc
    return target


def _csv_value(value: float | int | None) -> str:
    return "" if value is None else str(value)


def _resolve_format(path: Path, format: str | None) -> str:
    if format is None:
        suffix = path.suffix.lower()
        if suffix == ".csv":
            return "csv"
        if suffix in {".jsonl", ".ndjson"}:
            return "jsonl"
        raise ExportError(
            f"Unsupported export format for {path}; use .csv or .jsonl",
            path=path,
        )

    normalized = format.strip().lower()
    if normalized in {"csv"}:
        return "csv"
    if normalized in {"jsonl", "ndjson"}:
        return "jsonl"
    raise ExportError(
        f"Unsupported export format {format!r}; expected 'csv' or 'jsonl'",
        path=path,
    )


def _write_atomic(target: Path, content: str) -> None:
    parent = target.parent
    if not parent.exists():
        raise ExportError(
            f"Export directory does not exist: {parent}",
            path=target,
        )

    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=parent,
            prefix=f".{target.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temp_path = Path(handle.name)
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, target)
        temp_path = None
    except ExportError:
        raise
    except Exception as exc:
        raise ExportError(
            f"Could not write export file {target}: {exc}",
            path=target,
            cause=exc,
        ) from exc
    finally:
        if temp_path is not None:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass
