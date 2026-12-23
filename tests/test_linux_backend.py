"""Unit tests for Linux/WSL detection and the Linux CPU backend."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from hw_tui import collector
from hw_tui.backends import linux
from hw_tui.backends.linux import (
    LinuxCpuBackend,
    is_wsl,
    platform_label,
    read_linux_cpu_cores,
    read_linux_cpu_frequencies,
    read_proc_cpuinfo,
    read_sysfs_frequencies,
)
from hw_tui.models import CoreSample


def _write_sysfs_frequency(root, cpu_index: int, payload: str) -> None:
    directory = root / f"cpu{cpu_index}" / "cpufreq"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "scaling_cur_freq").write_text(payload, encoding="utf-8")


def test_is_wsl_detects_env_without_reading_proc() -> None:
    def fail_reader(path):
        raise AssertionError("proc should not be read when env identifies WSL")

    assert is_wsl({"WSL_DISTRO_NAME": "Ubuntu"}, read_text_fn=fail_reader) is True


def test_is_wsl_detects_microsoft_kernel_and_ignores_other_payloads() -> None:
    def version_reader(payload: str):
        return lambda path: payload

    assert (
        is_wsl(
            {},
            proc_version_path="/proc/version",
            read_text_fn=version_reader(
                "Linux version 5.15.153.1-microsoft-standard-WSL2"
            ),
        )
        is True
    )
    assert (
        is_wsl(
            {},
            proc_version_path="/proc/version",
            read_text_fn=version_reader(
                "Linux version 6.8.0-45-generic (buildd@lcy02)"
            ),
        )
        is False
    )
    assert (
        is_wsl(
            {"WSL_DISTRO_NAME": ""},
            proc_version_path="/proc/version",
            read_text_fn=version_reader("Linux version 6.8.0-generic"),
        )
        is False
    )


def test_platform_label_distinguishes_windows_linux_and_wsl() -> None:
    def fail_reader(path):
        raise AssertionError("Windows detection must not read Linux proc files")

    assert (
        platform_label("Windows", read_text_fn=fail_reader) == "Windows"
    )

    def linux_reader(path):
        return "Linux version 6.8.0-45-generic"

    assert platform_label("Linux", env={}, read_text_fn=linux_reader) == "Linux"
    assert (
        platform_label(
            "Linux",
            env={"WSL_DISTRO_NAME": "Ubuntu"},
            read_text_fn=linux_reader,
        )
        == "WSL"
    )

    def wsl_reader(path):
        return "Linux version 5.15.153.1-microsoft-standard-WSL2"

    assert platform_label("Linux", env={}, read_text_fn=wsl_reader) == "WSL"
    assert platform_label("Darwin", read_text_fn=fail_reader) == "Darwin"
    assert platform_label("", read_text_fn=fail_reader) == "Unknown"


def test_platform_label_uses_platform_module_and_safe_file_reads(
    monkeypatch,
) -> None:
    monkeypatch.setattr(linux.platform, "system", lambda: "Linux")
    monkeypatch.setattr(
        linux,
        "read_text",
        lambda path: "Linux version 5.15.153.1-microsoft-standard-WSL2",
    )

    assert platform_label() == "WSL"

    monkeypatch.setattr(linux.platform, "system", lambda: "Windows")

    def fail_reader(path):
        raise AssertionError("Windows must not read /proc/version")

    monkeypatch.setattr(linux, "read_text", fail_reader)

    assert platform_label() == "Windows"


def test_unreadable_proc_files_degrade_to_native_linux(monkeypatch) -> None:
    def deny(path):
        raise PermissionError("restricted container")

    monkeypatch.setattr(linux, "read_text", deny)

    assert is_wsl({}, proc_version_path="/proc/version") is False
    assert platform_label("Linux", env={}, proc_version_path="/proc/version") == "Linux"


def test_read_proc_cpuinfo_parses_entries_without_live_proc() -> None:
    cpuinfo = """
processor\t: 0
model name\t: Fake CPU Model
cpu MHz\t\t: 2400.000

processor\t: 1
model name\t: Fake CPU Model
cpu MHz\t\t: 3600.500
""".strip()
    entries = read_proc_cpuinfo(
        "/proc/cpuinfo",
        read_text_fn=lambda path: cpuinfo,
    )

    assert [(entry.processor, entry.model_name, entry.mhz) for entry in entries] == [
        (0, "Fake CPU Model", 2400.0),
        (1, "Fake CPU Model", 3600.5),
    ]
    assert read_proc_cpuinfo("/missing") == []


def test_sysfs_frequencies_convert_khz_to_mhz_and_handle_gaps(tmp_path) -> None:
    _write_sysfs_frequency(tmp_path, 0, "2400000\n")
    _write_sysfs_frequency(tmp_path, 1, "1800000\n")
    _write_sysfs_frequency(tmp_path, 3, "not-a-number\n")

    frequencies = read_sysfs_frequencies(4, sysfs_root=tmp_path)

    assert frequencies == [2400.0, 1800.0, None, None]


def test_sysfs_file_read_errors_never_raise(monkeypatch) -> None:
    def deny(path):
        raise OSError("permission denied")

    def unavailable_frequency(*, percpu=False):
        raise NotImplementedError

    monkeypatch.setattr(linux, "read_text", deny)
    monkeypatch.setattr(linux.psutil, "cpu_freq", unavailable_frequency)

    assert read_sysfs_frequencies(2, sysfs_root="/sys") == [None, None]
    assert read_linux_cpu_frequencies(2, sysfs_root="/sys") == [None, None]


def test_frequencies_prefer_sysfs_then_psutil_then_none(
    monkeypatch, tmp_path
) -> None:
    _write_sysfs_frequency(tmp_path, 0, "2400000\n")
    _write_sysfs_frequency(tmp_path, 1, "1800000\n")

    def unexpected_cpu_freq(*, percpu=False):
        raise AssertionError("sysfs should satisfy all cores without psutil")

    monkeypatch.setattr(linux.psutil, "cpu_freq", unexpected_cpu_freq)

    assert read_linux_cpu_frequencies(2, sysfs_root=tmp_path) == [
        2400.0,
        1800.0,
    ]

    _write_sysfs_frequency(tmp_path, 1, "1800000\n")
    (tmp_path / "cpu1" / "cpufreq" / "scaling_cur_freq").unlink()

    monkeypatch.setattr(
        linux.psutil,
        "cpu_freq",
        lambda *, percpu=False: [
            SimpleNamespace(current=1100.0),
            SimpleNamespace(current=2200.0),
        ],
    )

    assert read_linux_cpu_frequencies(2, sysfs_root=tmp_path) == [
        2400.0,
        2200.0,
    ]

    def aggregate_only(*, percpu=False):
        if percpu:
            raise NotImplementedError
        return SimpleNamespace(current=2800.0)

    monkeypatch.setattr(linux.psutil, "cpu_freq", aggregate_only)

    assert read_linux_cpu_frequencies(2, sysfs_root=tmp_path) == [
        2400.0,
        2800.0,
    ]

    def always_fails(*, percpu=False):
        raise NotImplementedError

    monkeypatch.setattr(linux.psutil, "cpu_freq", always_fails)

    assert read_linux_cpu_frequencies(2, sysfs_root=tmp_path) == [
        2400.0,
        None,
    ]


def test_frequency_fallback_uses_psutil_when_sysfs_missing(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(
        linux.psutil,
        "cpu_freq",
        lambda *, percpu=False: [
            SimpleNamespace(current=3000.0),
            SimpleNamespace(current=3100.0),
        ],
    )

    assert read_linux_cpu_frequencies(2, sysfs_root=tmp_path) == [
        3000.0,
        3100.0,
    ]


def test_linux_cpu_backend_reads_non_blocking_loads_and_frequencies(
    monkeypatch, tmp_path
) -> None:
    _write_sysfs_frequency(tmp_path, 0, "2600000\n")
    calls: list[tuple[float | None, bool]] = []

    def fake_cpu_percent(*, interval=None, percpu=False):
        calls.append((interval, percpu))
        return [12.5, 50.0]

    monkeypatch.setattr(linux.psutil, "cpu_percent", fake_cpu_percent)
    monkeypatch.setattr(
        linux.psutil,
        "cpu_freq",
        lambda *, percpu=False: [SimpleNamespace(current=2000.0)],
    )

    backend = LinuxCpuBackend(
        sysfs_cpu_root=tmp_path,
        platform_system=lambda: "Linux",
    )

    assert backend.name == "linux-cpu"
    assert backend.is_available() is True
    assert backend.capabilities.supports_per_core_freq is True
    assert backend.capabilities.gpu_source is None
    assert backend.read_cpu_cores() == [
        CoreSample(core=0, load_pct=12.5, freq_mhz=2600.0),
        CoreSample(core=1, load_pct=50.0, freq_mhz=2000.0),
    ]
    assert calls == [(None, True)]


def test_linux_cpu_backend_unavailable_on_windows(monkeypatch) -> None:
    def unexpected_cpu_percent(*, interval=None, percpu=False):
        raise AssertionError("Windows must not query Linux CPU backend")

    monkeypatch.setattr(linux.psutil, "cpu_percent", unexpected_cpu_percent)
    backend = LinuxCpuBackend(platform_system=lambda: "Windows")

    assert backend.is_available() is False
    assert backend.read_cpu_cores() == []


def test_linux_cpu_backend_handles_all_file_and_psutil_failures(
    monkeypatch, tmp_path
) -> None:
    def deny(path):
        raise OSError("restricted container")

    monkeypatch.setattr(linux, "read_text", deny)
    monkeypatch.setattr(
        linux.psutil,
        "cpu_percent",
        lambda *, interval=None, percpu=False: [10.0, 20.0],
    )

    def broken_cpu_freq(*, percpu=False):
        raise NotImplementedError

    monkeypatch.setattr(linux.psutil, "cpu_freq", broken_cpu_freq)

    assert read_linux_cpu_cores(sysfs_root=tmp_path) == [
        CoreSample(core=0, load_pct=10.0, freq_mhz=None),
        CoreSample(core=1, load_pct=20.0, freq_mhz=None),
    ]


def test_default_backends_include_linux_backend_only_on_non_windows(
    monkeypatch,
) -> None:
    monkeypatch.delenv("HW_TUI_ENABLE_WINDOWS_SENSORS", raising=False)
    monkeypatch.setattr(collector.platform, "system", lambda: "Windows")

    assert [backend.name for backend in collector.default_backends()] == [
        "psutil-cpu",
        "nvidia-nvml",
    ]

    monkeypatch.setattr(collector.platform, "system", lambda: "Linux")
    backends = collector.default_backends()

    assert [backend.name for backend in backends] == [
        "linux-cpu",
        "psutil-cpu",
        "nvidia-nvml",
    ]
    assert isinstance(backends[0], LinuxCpuBackend)


def test_collect_snapshot_surfaces_wsl_linux_and_windows_labels(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setattr(collector.platform, "system", lambda: "Windows")

    def fail_reader(path):
        raise AssertionError("Windows snapshot label must not read /proc")

    monkeypatch.setattr(linux, "read_text", fail_reader)
    assert collector.collect_snapshot([]).platform_label == "Windows"

    monkeypatch.setattr(collector.platform, "system", lambda: "Linux")
    monkeypatch.delenv("WSL_DISTRO_NAME", raising=False)
    monkeypatch.setattr(
        linux,
        "read_text",
        lambda path: "Linux version 6.8.0-45-generic",
    )
    assert collector.collect_snapshot([]).platform_label == "Linux"

    monkeypatch.setattr(
        linux,
        "read_text",
        lambda path: "Linux version 5.15.153.1-microsoft-standard-WSL2",
    )
    assert collector.collect_snapshot([]).platform_label == "WSL"

    monkeypatch.setenv("WSL_DISTRO_NAME", "Ubuntu")
    monkeypatch.setattr(linux, "read_text", lambda path: "Linux version 6.8.0")
    assert collector.collect_snapshot([]).platform_label == "WSL"


def test_collect_snapshot_uses_linux_backend_on_linux(monkeypatch, tmp_path) -> None:
    _write_sysfs_frequency(tmp_path, 0, "2400000\n")
    _write_sysfs_frequency(tmp_path, 1, "1800000\n")
    monkeypatch.setattr(collector.platform, "system", lambda: "Linux")
    monkeypatch.delenv("WSL_DISTRO_NAME", raising=False)
    monkeypatch.delenv("HW_TUI_ENABLE_WINDOWS_SENSORS", raising=False)
    monkeypatch.setattr(collector, "pynvml", None)
    monkeypatch.setattr(
        linux,
        "read_linux_nvidia_gpus",
        lambda nvml_reader=None, smi_reader=None: [],
    )
    monkeypatch.setattr(linux, "SYSFS_CPU_ROOT", tmp_path)
    monkeypatch.setattr(
        linux,
        "read_text",
        lambda path: (
            "Linux version 6.8.0-45-generic"
            if str(path) == linux.PROC_VERSION_PATH
            else Path(path).read_text(encoding="utf-8")
        ),
    )
    monkeypatch.setattr(
        linux.psutil,
        "cpu_percent",
        lambda *, interval=None, percpu=False: [10.0, 20.0],
    )
    monkeypatch.setattr(
        linux.psutil,
        "cpu_freq",
        lambda *, percpu=False: [
            SimpleNamespace(current=2000.0),
            SimpleNamespace(current=2000.0),
        ],
    )

    snapshot = collector.collect_snapshot()

    assert snapshot.platform_label == "Linux"
    assert snapshot.cores == [
        CoreSample(core=0, load_pct=10.0, freq_mhz=2400.0),
        CoreSample(core=1, load_pct=20.0, freq_mhz=1800.0),
    ]
    assert snapshot.gpus == []
