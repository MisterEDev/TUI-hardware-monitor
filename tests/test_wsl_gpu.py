"""Unit tests for the WSL/Linux nvidia-smi GPU fallback."""

from __future__ import annotations

import subprocess
from dataclasses import FrozenInstanceError
from types import SimpleNamespace

import pytest

from hw_tui import collector
from hw_tui.backends import linux
from hw_tui.backends.linux import (
    parse_nvidia_smi_csv,
    read_linux_nvidia_gpus,
    read_nvidia_smi_gpus,
)
from hw_tui.models import GpuSample


def test_parse_nvidia_smi_csv_normalizes_valid_rows() -> None:
    output = (
        "NVIDIA GeForce RTX 4090, 42, 2048, 24576, 65\n"
        "\n"
        "  NVIDIA A100  ,  12.5 , 1024 , 40960 , 70 \n"
    )

    assert parse_nvidia_smi_csv(output) == [
        GpuSample(
            name="NVIDIA GeForce RTX 4090",
            load_pct=42.0,
            mem_used_mb=2048.0,
            mem_total_mb=24576.0,
            temp_c=65.0,
        ),
        GpuSample(
            name="NVIDIA A100",
            load_pct=12.5,
            mem_used_mb=1024.0,
            mem_total_mb=40960.0,
            temp_c=70.0,
        ),
    ]


def test_parse_nvidia_smi_csv_handles_na_and_unparseable_fields() -> None:
    output = "\n".join(
        [
            "not a csv row",
            "[N/A], 10, 100, 1000, 50",
            ", 10, 100, 1000, 50",
            "GPU With Garbage, abc, [N/A], -5, nan",
            "GPU Out Of Range, 150, 2048, 8192, 65",
            "GPU Valid, 50, 2048, 8192, 72",
        ]
    )

    gpus = parse_nvidia_smi_csv(output)

    assert gpus == [
        GpuSample(
            name="GPU With Garbage",
            load_pct=None,
            mem_used_mb=None,
            mem_total_mb=None,
            temp_c=None,
        ),
        GpuSample(
            name="GPU Out Of Range",
            load_pct=None,
            mem_used_mb=2048.0,
            mem_total_mb=8192.0,
            temp_c=65.0,
        ),
        GpuSample(
            name="GPU Valid",
            load_pct=50.0,
            mem_used_mb=2048.0,
            mem_total_mb=8192.0,
            temp_c=72.0,
        ),
    ]
    with pytest.raises(FrozenInstanceError):
        gpus[0].temp_c = 55.0  # type: ignore[misc]


def test_parse_nvidia_smi_csv_supports_not_supported_values_and_commas() -> None:
    output = (
        "NVIDIA RTX, Special Edition, [N/A], [Not Supported], 16384, [N/A]\n"
    )

    assert parse_nvidia_smi_csv(output) == [
        GpuSample(
            name="NVIDIA RTX, Special Edition",
            load_pct=None,
            mem_used_mb=None,
            mem_total_mb=16384.0,
            temp_c=None,
        )
    ]
    assert parse_nvidia_smi_csv("") == []
    assert parse_nvidia_smi_csv(None) == []  # type: ignore[arg-type]


def test_read_nvidia_smi_gpus_uses_bounded_subprocess(monkeypatch) -> None:
    calls: list[tuple[list[str], dict[str, object]]] = []

    def fake_run(args, **kwargs):
        calls.append((list(args), kwargs))
        return SimpleNamespace(
            returncode=0,
            stdout="NVIDIA GeForce RTX 4090, 42, 2048, 24576, 65\n",
            stderr="",
        )

    monkeypatch.setattr(linux.subprocess, "run", fake_run)

    gpus = read_nvidia_smi_gpus()

    assert gpus == [
        GpuSample(
            name="NVIDIA GeForce RTX 4090",
            load_pct=42.0,
            mem_used_mb=2048.0,
            mem_total_mb=24576.0,
            temp_c=65.0,
        )
    ]
    assert calls == [
        (
            list(linux.NVIDIA_SMI_COMMAND),
            {
                "capture_output": True,
                "text": True,
                "timeout": 1.0,
                "shell": False,
                "check": False,
            },
        )
    ]


@pytest.mark.parametrize(
    "error",
    [
        FileNotFoundError("nvidia-smi"),
        PermissionError("nvidia-smi is not executable"),
        subprocess.TimeoutExpired("nvidia-smi", 1.0),
        OSError("nvidia-smi failed"),
    ],
)
def test_read_nvidia_smi_gpus_returns_empty_when_binary_missing_or_fails(
    monkeypatch, error: Exception
) -> None:
    def fake_run(*args, **kwargs):
        raise error

    monkeypatch.setattr(linux.subprocess, "run", fake_run)

    assert read_nvidia_smi_gpus() == []


def test_read_nvidia_smi_gpus_handles_nonzero_status_and_malformed_output(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        linux.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=1,
            stdout="NVIDIA GPU, 50, 100, 1000, 55\n",
        ),
    )
    assert read_nvidia_smi_gpus() == []

    monkeypatch.setattr(
        linux.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=0,
            stdout="garbage\n\nGPU, [N/A], bad, 8192, [N/A]\n",
        ),
    )
    assert read_nvidia_smi_gpus() == [
        GpuSample(
            name="GPU",
            load_pct=None,
            mem_used_mb=None,
            mem_total_mb=8192.0,
            temp_c=None,
        )
    ]

    monkeypatch.setattr(
        linux.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout=None),
    )
    assert read_nvidia_smi_gpus() == []


def test_read_linux_nvidia_gpus_prefers_nvml() -> None:
    nvml_gpu = GpuSample("NVML GPU", 10.0, 100.0, 1000.0, 40.0)

    def smi_reader():
        raise AssertionError("nvidia-smi should not run when NVML succeeds")

    assert read_linux_nvidia_gpus(
        lambda: [nvml_gpu],
        smi_reader=smi_reader,
    ) == [nvml_gpu]


def test_read_linux_nvidia_gpus_falls_back_when_nvml_fails_or_is_empty() -> None:
    smi_gpu = GpuSample("SMI GPU", 80.0, 2000.0, 8192.0, 70.0)

    def smi_reader():
        return [smi_gpu]

    def failing_nvml():
        raise RuntimeError("NVML unavailable")

    assert read_linux_nvidia_gpus(lambda: [], smi_reader=smi_reader) == [smi_gpu]
    assert read_linux_nvidia_gpus(lambda: None, smi_reader=smi_reader) == [smi_gpu]
    assert read_linux_nvidia_gpus(failing_nvml, smi_reader=smi_reader) == [smi_gpu]


def test_read_linux_nvidia_gpus_returns_empty_when_both_sources_fail() -> None:
    def failing_smi():
        raise RuntimeError("nvidia-smi exploded")

    assert read_linux_nvidia_gpus(lambda: [], smi_reader=failing_smi) == []
    assert read_linux_nvidia_gpus(lambda: [], smi_reader=lambda: None) == []


def test_read_linux_nvidia_gpus_defaults_to_collector_nvml_then_smi(
    monkeypatch,
) -> None:
    smi_gpu = GpuSample("SMI GPU", 80.0, 2000.0, 8192.0, 70.0)
    calls: list[str] = []
    monkeypatch.setattr(
        collector,
        "read_nvidia_gpus",
        lambda: calls.append("nvml") or [],
    )
    monkeypatch.setattr(
        linux,
        "read_nvidia_smi_gpus",
        lambda: calls.append("smi") or [smi_gpu],
    )

    assert read_linux_nvidia_gpus() == [smi_gpu]
    assert calls == ["nvml", "smi"]


def test_nvidia_gpu_backend_uses_smi_fallback_on_linux(monkeypatch) -> None:
    smi_gpu = GpuSample("SMI GPU", 80.0, 2000.0, 8192.0, 70.0)
    calls: list[str] = []
    monkeypatch.setattr(collector.platform, "system", lambda: "Linux")
    monkeypatch.setattr(
        collector,
        "read_nvidia_gpus",
        lambda: calls.append("nvml") or [],
    )
    monkeypatch.setattr(
        linux,
        "read_nvidia_smi_gpus",
        lambda: calls.append("smi") or [smi_gpu],
    )

    assert collector.NvidiaGpuBackend().read_gpus() == [smi_gpu]
    assert calls == ["nvml", "smi"]


def test_nvidia_gpu_backend_skips_smi_when_nvml_succeeds(monkeypatch) -> None:
    nvml_gpu = GpuSample("NVML GPU", 10.0, 100.0, 1000.0, 40.0)
    monkeypatch.setattr(collector.platform, "system", lambda: "Linux")
    monkeypatch.setattr(
        collector,
        "read_nvidia_gpus",
        lambda: [nvml_gpu],
    )

    def fail_smi():
        raise AssertionError("nvidia-smi should not run when NVML succeeds")

    monkeypatch.setattr(linux, "read_nvidia_smi_gpus", fail_smi)

    assert collector.NvidiaGpuBackend().read_gpus() == [nvml_gpu]


def test_nvidia_gpu_backend_keeps_windows_behavior_without_smi_fallback(
    monkeypatch,
) -> None:
    monkeypatch.setattr(collector.platform, "system", lambda: "Windows")
    monkeypatch.setattr(collector, "read_nvidia_gpus", lambda: [])

    def fail_smi():
        raise AssertionError("Windows backend must not invoke nvidia-smi")

    monkeypatch.setattr(linux, "read_nvidia_smi_gpus", fail_smi)

    assert collector.NvidiaGpuBackend().read_gpus() == []


def test_nvidia_gpu_backend_returns_empty_when_both_linux_sources_are_missing(
    monkeypatch,
) -> None:
    monkeypatch.setattr(collector.platform, "system", lambda: "Linux")
    monkeypatch.setattr(collector, "read_nvidia_gpus", lambda: [])
    monkeypatch.setattr(
        linux.subprocess,
        "run",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            FileNotFoundError("nvidia-smi")
        ),
    )

    assert collector.NvidiaGpuBackend().read_gpus() == []
