"""Unit tests for snapshot export serializers and atomic file writing."""

from __future__ import annotations

import csv
import io
import json

import pytest

from hw_tui import exporter
from hw_tui.exporter import (
    ExportError,
    format_snapshot_csv,
    format_snapshot_jsonl,
    write_export_file,
)
from hw_tui.models import CoreSample, GpuSample, HardwareSnapshot

SNAPSHOT = HardwareSnapshot(
    platform_label="Windows",
    cores=[
        CoreSample(core=0, load_pct=12.5, freq_mhz=3200.0),
        CoreSample(core=1, load_pct=50.0, freq_mhz=None),
    ],
    gpus=[
        GpuSample(
            name="Test GPU",
            load_pct=42.0,
            mem_used_mb=1024.0,
            mem_total_mb=8192.0,
            temp_c=65.0,
        ),
        GpuSample(
            name="Fallback GPU",
            load_pct=None,
            mem_used_mb=None,
            mem_total_mb=None,
            temp_c=None,
        ),
    ],
)


def test_csv_has_expected_headers_and_rows() -> None:
    content = format_snapshot_csv(SNAPSHOT)
    rows = list(csv.DictReader(io.StringIO(content)))

    assert content.splitlines()[0] == (
        "record_type,platform,core,load_pct,freq_mhz,"
        "gpu_index,gpu_name,mem_used_mb,mem_total_mb,temp_c"
    )
    assert len(rows) == 4

    assert rows[0] == {
        "record_type": "cpu",
        "platform": "Windows",
        "core": "0",
        "load_pct": "12.5",
        "freq_mhz": "3200.0",
        "gpu_index": "",
        "gpu_name": "",
        "mem_used_mb": "",
        "mem_total_mb": "",
        "temp_c": "",
    }
    assert rows[1]["record_type"] == "cpu"
    assert rows[1]["core"] == "1"
    assert rows[1]["load_pct"] == "50.0"
    assert rows[1]["freq_mhz"] == ""

    assert rows[2]["record_type"] == "gpu"
    assert rows[2]["platform"] == "Windows"
    assert rows[2]["core"] == ""
    assert rows[2]["load_pct"] == "42.0"
    assert rows[2]["gpu_index"] == "0"
    assert rows[2]["gpu_name"] == "Test GPU"
    assert rows[2]["mem_used_mb"] == "1024.0"
    assert rows[2]["mem_total_mb"] == "8192.0"
    assert rows[2]["temp_c"] == "65.0"

    assert rows[3]["record_type"] == "gpu"
    assert rows[3]["gpu_index"] == "1"
    assert rows[3]["gpu_name"] == "Fallback GPU"
    assert rows[3]["load_pct"] == ""
    assert rows[3]["mem_used_mb"] == ""
    assert rows[3]["mem_total_mb"] == ""
    assert rows[3]["temp_c"] == ""


def test_csv_serializes_empty_snapshot_with_header_only() -> None:
    empty = HardwareSnapshot(platform_label="Linux", cores=[], gpus=[])

    content = format_snapshot_csv(empty)
    rows = list(csv.reader(io.StringIO(content)))

    assert len(rows) == 1
    assert rows[0] == list(exporter.CSV_COLUMNS)


def test_jsonl_has_expected_schema_and_null_values() -> None:
    content = format_snapshot_jsonl(SNAPSHOT)
    lines = content.splitlines()
    records = [json.loads(line) for line in lines]

    assert len(records) == 4
    assert records[0] == {
        "record_type": "cpu",
        "platform": "Windows",
        "core": 0,
        "load_pct": 12.5,
        "freq_mhz": 3200.0,
    }
    assert records[1] == {
        "record_type": "cpu",
        "platform": "Windows",
        "core": 1,
        "load_pct": 50.0,
        "freq_mhz": None,
    }
    assert records[2] == {
        "record_type": "gpu",
        "platform": "Windows",
        "gpu_index": 0,
        "name": "Test GPU",
        "load_pct": 42.0,
        "mem_used_mb": 1024.0,
        "mem_total_mb": 8192.0,
        "temp_c": 65.0,
    }
    assert records[3] == {
        "record_type": "gpu",
        "platform": "Windows",
        "gpu_index": 1,
        "name": "Fallback GPU",
        "load_pct": None,
        "mem_used_mb": None,
        "mem_total_mb": None,
        "temp_c": None,
    }
    assert "null" in content


def test_empty_jsonl_snapshot_returns_empty_content() -> None:
    empty = HardwareSnapshot(platform_label="Linux", cores=[], gpus=[])

    assert format_snapshot_jsonl(empty) == ""


def test_serializers_do_not_mutate_snapshot() -> None:
    cores_before = list(SNAPSHOT.cores)
    gpus_before = list(SNAPSHOT.gpus)

    format_snapshot_csv(SNAPSHOT)
    format_snapshot_jsonl(SNAPSHOT)

    assert list(SNAPSHOT.cores) == cores_before
    assert list(SNAPSHOT.gpus) == gpus_before
    assert SNAPSHOT.cores[1].freq_mhz is None
    assert SNAPSHOT.gpus[1].load_pct is None


def test_write_export_file_writes_parseable_csv_and_jsonl(tmp_path) -> None:
    csv_path = write_export_file(tmp_path / "snapshot.csv", SNAPSHOT)
    jsonl_path = write_export_file(tmp_path / "snapshot.jsonl", SNAPSHOT)

    assert csv_path == tmp_path / "snapshot.csv"
    assert jsonl_path == tmp_path / "snapshot.jsonl"

    with csv_path.open(encoding="utf-8", newline="") as handle:
        csv_rows = list(csv.DictReader(handle))
    assert len(csv_rows) == 4

    with jsonl_path.open(encoding="utf-8") as handle:
        json_records = [json.loads(line) for line in handle if line.strip()]
    assert len(json_records) == 4
    assert json_records[3]["temp_c"] is None


def test_write_export_file_supports_explicit_format(tmp_path) -> None:
    target = tmp_path / "snapshot.txt"

    write_export_file(target, SNAPSHOT, format="jsonl")

    records = [
        json.loads(line)
        for line in target.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(records) == 4


def test_write_export_file_replaces_existing_file_atomically(tmp_path) -> None:
    target = tmp_path / "snapshot.csv"
    target.write_text("old content", encoding="utf-8")

    write_export_file(target, SNAPSHOT)

    assert target.read_text(encoding="utf-8") == format_snapshot_csv(SNAPSHOT)
    assert [entry.name for entry in tmp_path.iterdir()] == ["snapshot.csv"]


def test_write_export_file_cleans_temp_file_when_replace_fails(
    tmp_path, monkeypatch
) -> None:
    target = tmp_path / "snapshot.csv"
    target.write_text("original", encoding="utf-8")

    def fail_replace(src, dst) -> None:
        raise OSError("replace failed")

    monkeypatch.setattr(exporter.os, "replace", fail_replace)

    with pytest.raises(ExportError) as exc_info:
        write_export_file(target, SNAPSHOT)

    assert exc_info.value.path == target
    assert isinstance(exc_info.value.cause, OSError)
    assert target.read_text(encoding="utf-8") == "original"
    assert [entry.name for entry in tmp_path.iterdir()] == ["snapshot.csv"]


def test_write_export_file_cleans_temp_file_when_write_fails(
    tmp_path, monkeypatch
) -> None:
    target = tmp_path / "snapshot.jsonl"

    class FailingHandle:
        def __init__(self, path) -> None:
            self.name = str(path)

        def __enter__(self) -> "FailingHandle":
            return self

        def __exit__(self, *args) -> None:
            return None

        def write(self, content: str) -> None:
            raise OSError("disk full")

    # Use a real temp file path so cleanup behavior is observable.
    def fake_named_tempfile(*args, **kwargs):
        handle_path = tmp_path / f"{kwargs['prefix']}created{kwargs['suffix']}"
        handle_path.touch()
        return FailingHandle(handle_path)

    monkeypatch.setattr(exporter.tempfile, "NamedTemporaryFile", fake_named_tempfile)

    with pytest.raises(ExportError) as exc_info:
        write_export_file(target, SNAPSHOT)

    assert exc_info.value.path == target
    assert not (tmp_path / f".snapshot.jsonl.created.tmp").exists()
    assert not target.exists()


def test_write_export_file_rejects_unknown_or_missing_format(tmp_path) -> None:
    with pytest.raises(ExportError):
        write_export_file(tmp_path / "snapshot.txt", SNAPSHOT)

    with pytest.raises(ExportError):
        write_export_file(tmp_path / "snapshot.csv", SNAPSHOT, format="xml")


def test_write_export_file_reports_missing_directory(tmp_path) -> None:
    target = tmp_path / "missing" / "snapshot.csv"

    with pytest.raises(ExportError) as exc_info:
        write_export_file(target, SNAPSHOT)

    assert exc_info.value.path == target
    assert not target.exists()
    assert list(tmp_path.iterdir()) == []
