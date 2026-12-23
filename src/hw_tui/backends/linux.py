"""Linux/WSL environment detection and CPU telemetry backend."""

from __future__ import annotations

import logging
import math
import os
import platform
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import psutil

from ..models import CoreSample, GpuSample
from .base import BackendCapabilities, TelemetryBackend

logger = logging.getLogger(__name__)

PROC_VERSION_PATH = "/proc/version"
PROC_CPUINFO_PATH = "/proc/cpuinfo"
SYSFS_CPU_ROOT = "/sys/devices/system/cpu"
WSL_ENV_VAR = "WSL_DISTRO_NAME"
WINDOWS_LABEL = "Windows"
LINUX_LABEL = "Linux"
WSL_LABEL = "WSL"
UNKNOWN_LABEL = "Unknown"

NVIDIA_SMI_COMMAND = (
    "nvidia-smi",
    "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu",
    "--format=csv,noheader,nounits",
)
NVIDIA_SMI_TIMEOUT_SECONDS = 1.0
_NA_VALUES = {"", "n/a", "[n/a]", "not supported", "[not supported]"}

PathLike = str | os.PathLike[str]
TextReader = Callable[[PathLike], str | None]
CommandRunner = Callable[..., object]


def read_text(path: PathLike) -> str | None:
    """Read a text file safely, returning ``None`` on any ``OSError``."""

    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except OSError:
        return None


def _safe_read(reader: TextReader, path: PathLike) -> str | None:
    try:
        return reader(path)
    except OSError:
        return None


def is_wsl(
    env: Mapping[str, str] | None = None,
    *,
    proc_version_path: PathLike | None = None,
    read_text_fn: TextReader | None = None,
) -> bool:
    """Return whether the current Linux environment is WSL (1 or 2)."""

    values = os.environ if env is None else env
    if values.get(WSL_ENV_VAR, "").strip():
        return True

    target = PROC_VERSION_PATH if proc_version_path is None else proc_version_path
    reader = read_text if read_text_fn is None else read_text_fn
    version = _safe_read(reader, target)
    if not isinstance(version, str):
        return False
    return "microsoft" in version.casefold()


def platform_label(
    system: str | None = None,
    *,
    env: Mapping[str, str] | None = None,
    proc_version_path: PathLike | None = None,
    read_text_fn: TextReader | None = None,
) -> str:
    """Return a human-readable platform label (``Windows``, ``Linux``, or ``WSL``)."""

    if system is None:
        try:
            system = platform.system()
        except Exception:
            system = ""
    if not system:
        return UNKNOWN_LABEL
    if system == LINUX_LABEL:
        if is_wsl(
            env=env,
            proc_version_path=proc_version_path,
            read_text_fn=read_text_fn,
        ):
            return WSL_LABEL
        return LINUX_LABEL
    return system


detect_platform_label = platform_label


@dataclass(frozen=True)
class CpuInfoEntry:
    """One processor block parsed from ``/proc/cpuinfo``."""

    processor: int
    model_name: str | None = None
    mhz: float | None = None


def read_proc_cpuinfo(
    path: PathLike | None = None,
    *,
    read_text_fn: TextReader | None = None,
) -> list[CpuInfoEntry]:
    """Parse processor entries from a ``/proc/cpuinfo`` payload safely."""

    target = PROC_CPUINFO_PATH if path is None else path
    reader = read_text if read_text_fn is None else read_text_fn
    text = _safe_read(reader, target)
    if not text:
        return []

    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    entries: list[CpuInfoEntry] = []
    for block in normalized.split("\n\n"):
        processor = len(entries)
        model_name: str | None = None
        mhz: float | None = None
        has_fields = False
        for line in block.splitlines():
            if ":" not in line:
                continue
            key, value = line.split(":", 1)
            key = key.strip().lower()
            value = value.strip()
            if key == "processor":
                has_fields = True
                try:
                    processor = int(value)
                except ValueError:
                    pass
            elif key == "model name":
                has_fields = True
                model_name = value or None
            elif key == "cpu mhz":
                has_fields = True
                try:
                    parsed = float(value)
                except ValueError:
                    parsed = None
                if parsed is not None and math.isfinite(parsed) and parsed > 0:
                    mhz = parsed
        if has_fields:
            entries.append(
                CpuInfoEntry(
                    processor=processor,
                    model_name=model_name,
                    mhz=mhz,
                )
            )
    return entries


def _normalize_cpu_name(value: object) -> str | None:
    """Strip and collapse whitespace in a CPU model name."""

    if not isinstance(value, str):
        return None
    cleaned = " ".join(value.split())
    return cleaned or None


def parse_cpu_model_name(cpuinfo: str | None) -> str | None:
    """Return the first ``model name`` value from a ``/proc/cpuinfo`` payload."""

    if not isinstance(cpuinfo, str) or not cpuinfo:
        return None
    normalized = cpuinfo.replace("\r\n", "\n").replace("\r", "\n")
    for line in normalized.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        if key.strip().casefold() == "model name":
            name = _normalize_cpu_name(value)
            if name is not None:
                return name
    return None


def read_linux_cpu_name(
    *,
    proc_cpuinfo_path: PathLike | None = None,
    read_text_fn: TextReader | None = None,
    platform_processor: Callable[[], str] | None = None,
) -> str | None:
    """Resolve the CPU model name from procfs, falling back to platform info."""

    target = PROC_CPUINFO_PATH if proc_cpuinfo_path is None else proc_cpuinfo_path
    reader = read_text if read_text_fn is None else read_text_fn
    name = parse_cpu_model_name(_safe_read(reader, target))
    if name is not None:
        return name
    processor_fn = (
        platform.processor if platform_processor is None else platform_processor
    )
    try:
        raw = processor_fn()
    except Exception:
        return None
    return _normalize_cpu_name(raw)


def read_sysfs_frequency(
    cpu_index: int,
    *,
    sysfs_root: PathLike | None = None,
    read_text_fn: TextReader | None = None,
) -> float | None:
    """Read one core's ``scaling_cur_freq`` kHz node and convert it to MHz."""

    root = SYSFS_CPU_ROOT if sysfs_root is None else sysfs_root
    path = Path(root) / f"cpu{cpu_index}" / "cpufreq" / "scaling_cur_freq"
    reader = read_text if read_text_fn is None else read_text_fn
    raw = _safe_read(reader, path)
    if raw is None:
        return None
    try:
        khz = float(raw.strip())
    except (TypeError, ValueError):
        return None
    if not math.isfinite(khz) or khz <= 0:
        return None
    return khz / 1000.0


def read_sysfs_frequencies(
    core_count: int,
    *,
    sysfs_root: PathLike | None = None,
    read_text_fn: TextReader | None = None,
) -> list[float | None]:
    """Read per-core MHz frequencies from sysfs, returning ``None`` per gap."""

    return [
        read_sysfs_frequency(
            index,
            sysfs_root=sysfs_root,
            read_text_fn=read_text_fn,
        )
        for index in range(max(0, core_count))
    ]


def _frequency_value(reading: object) -> float | None:
    current = getattr(reading, "current", None)
    if current is None or isinstance(current, bool):
        return None
    try:
        value = float(current)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if not math.isfinite(value) or value <= 0:
        return None
    return value


def _read_aggregate_frequency() -> float | None:
    try:
        aggregate = psutil.cpu_freq()
    except Exception:
        return None
    if aggregate is None:
        return None
    return _frequency_value(aggregate)


def _read_psutil_frequencies(core_count: int) -> list[float | None]:
    """Read psutil per-core MHz frequencies with an aggregate fallback."""

    readings: list[float | None] = []
    try:
        per_core = psutil.cpu_freq(percpu=True)
    except Exception:
        per_core = None
    if isinstance(per_core, (list, tuple)):
        readings = [_frequency_value(entry) for entry in per_core]

    fallback = readings[0] if readings else None
    if fallback is None:
        fallback = _read_aggregate_frequency()

    frequencies: list[float | None] = []
    for index in range(max(0, core_count)):
        if index < len(readings) and readings[index] is not None:
            frequencies.append(readings[index])
        else:
            frequencies.append(fallback)
    return frequencies


def read_linux_cpu_frequencies(
    core_count: int | None = None,
    *,
    sysfs_root: PathLike | None = None,
    proc_cpuinfo_path: PathLike | None = None,
    read_text_fn: TextReader | None = None,
) -> list[float | None]:
    """Read frequencies from sysfs, falling back to psutil and then ``None``."""

    if core_count is None:
        entries = read_proc_cpuinfo(
            proc_cpuinfo_path,
            read_text_fn=read_text_fn,
        )
        core_count = len(entries)

    sysfs = read_sysfs_frequencies(
        core_count,
        sysfs_root=sysfs_root,
        read_text_fn=read_text_fn,
    )
    if all(frequency is not None for frequency in sysfs):
        return sysfs

    psutil_frequencies = _read_psutil_frequencies(core_count)
    return [
        sysfs_value if sysfs_value is not None else psutil_value
        for sysfs_value, psutil_value in zip(sysfs, psutil_frequencies)
    ]


def read_linux_cpu_cores(
    *,
    sysfs_root: PathLike | None = None,
    proc_cpuinfo_path: PathLike | None = None,
) -> list[CoreSample]:
    """Read non-blocking per-core load and frequency samples on Linux."""

    try:
        raw_loads = psutil.cpu_percent(interval=None, percpu=True)
    except Exception:
        return []
    if not raw_loads:
        return []

    loads = [float(load) for load in raw_loads]
    frequencies = read_linux_cpu_frequencies(
        len(loads),
        sysfs_root=sysfs_root,
        proc_cpuinfo_path=proc_cpuinfo_path,
    )
    return [
        CoreSample(core=index, load_pct=load, freq_mhz=frequencies[index])
        for index, load in enumerate(loads)
    ]


def _optional_float(value: str) -> float | None:
    cleaned = value.strip()
    if cleaned.casefold() in _NA_VALUES:
        return None
    try:
        parsed = float(cleaned)
    except ValueError:
        return None
    if not math.isfinite(parsed):
        return None
    return parsed


def _optional_percentage(value: str) -> float | None:
    parsed = _optional_float(value)
    if parsed is None or parsed < 0.0 or parsed > 100.0:
        return None
    return parsed


def _optional_nonnegative(value: str) -> float | None:
    parsed = _optional_float(value)
    if parsed is None or parsed < 0.0:
        return None
    return parsed


def _optional_temperature(value: str) -> float | None:
    parsed = _optional_float(value)
    if parsed is None or parsed < -273.15 or parsed > 1000.0:
        return None
    return parsed


def parse_nvidia_smi_csv(output: str) -> list[GpuSample]:
    """Parse ``nvidia-smi`` CSV rows defensively into immutable GPU samples."""

    if not isinstance(output, str) or not output.strip():
        return []

    gpus: list[GpuSample] = []
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        parts = [part.strip() for part in line.split(",")]
        if len(parts) < 5:
            logger.debug("Skipping malformed nvidia-smi row: %r", line)
            continue
        if len(parts) > 5:
            name = ", ".join(part.strip() for part in parts[:-4])
            metric_parts = parts[-4:]
        else:
            name = parts[0]
            metric_parts = parts[1:]
        if not name or name.casefold() in _NA_VALUES:
            logger.debug("Skipping nvidia-smi row without a GPU name")
            continue
        gpus.append(
            GpuSample(
                name=name,
                load_pct=_optional_percentage(metric_parts[0]),
                mem_used_mb=_optional_nonnegative(metric_parts[1]),
                mem_total_mb=_optional_nonnegative(metric_parts[2]),
                temp_c=_optional_temperature(metric_parts[3]),
            )
        )
    return gpus


parse_nvidia_smi_gpus = parse_nvidia_smi_csv


def read_nvidia_smi_gpus(
    *,
    command: Sequence[str] | None = None,
    timeout: float = NVIDIA_SMI_TIMEOUT_SECONDS,
    runner: CommandRunner | None = None,
) -> list[GpuSample]:
    """Probe ``nvidia-smi`` with a bounded timeout and parse its GPU CSV."""

    args = list(NVIDIA_SMI_COMMAND if command is None else command)
    run = subprocess.run if runner is None else runner
    try:
        completed = run(
            args,
            capture_output=True,
            text=True,
            timeout=timeout,
            shell=False,
            check=False,
        )
    except Exception as exc:
        logger.debug("nvidia-smi probe failed: %s", exc)
        return []

    returncode = getattr(completed, "returncode", 0)
    if returncode not in (0, None):
        logger.debug("nvidia-smi exited with status %s", returncode)
        return []
    stdout = getattr(completed, "stdout", None)
    if isinstance(stdout, bytes):
        stdout = stdout.decode("utf-8", errors="replace")
    if not isinstance(stdout, str):
        return []
    return parse_nvidia_smi_csv(stdout)


def read_linux_nvidia_gpus(
    nvml_reader: Callable[[], list[GpuSample] | None] | None = None,
    *,
    smi_reader: Callable[[], list[GpuSample]] | None = None,
) -> list[GpuSample]:
    """Probe NVML first on Linux/WSL, falling back to ``nvidia-smi``."""

    reader = nvml_reader
    if reader is None:
        from .. import collector

        reader = collector.read_nvidia_gpus
    try:
        nvml_gpus = reader()
    except Exception as exc:
        logger.debug("NVML GPU probe failed: %s", exc)
        nvml_gpus = None
    if isinstance(nvml_gpus, list) and nvml_gpus:
        return nvml_gpus

    fallback = read_nvidia_smi_gpus if smi_reader is None else smi_reader
    try:
        smi_gpus = fallback()
    except Exception as exc:
        logger.debug("nvidia-smi GPU fallback failed: %s", exc)
        return []
    if not isinstance(smi_gpus, list):
        return []
    return [gpu for gpu in smi_gpus if isinstance(gpu, GpuSample)]


read_wsl_gpus = read_linux_nvidia_gpus


class LinuxCpuBackend(TelemetryBackend):
    """Linux/WSL CPU backend preferring sysfs frequencies over psutil."""

    name = "linux-cpu"

    def __init__(
        self,
        *,
        sysfs_cpu_root: PathLike | None = None,
        proc_cpuinfo_path: PathLike | None = None,
        platform_system: Callable[[], str] | None = None,
    ) -> None:
        self._sysfs_cpu_root = sysfs_cpu_root
        self._proc_cpuinfo_path = proc_cpuinfo_path
        self._platform_system = platform_system

    @property
    def capabilities(self) -> BackendCapabilities:
        return BackendCapabilities(
            supports_per_core_freq=True,
            gpu_source=None,
        )

    def is_available(self) -> bool:
        try:
            system = (
                self._platform_system()
                if self._platform_system is not None
                else platform.system()
            )
        except Exception:
            return False
        return system == LINUX_LABEL

    def read_cpu_cores(self) -> list[CoreSample]:
        if not self.is_available():
            return []
        return read_linux_cpu_cores(
            sysfs_root=self._sysfs_cpu_root,
            proc_cpuinfo_path=self._proc_cpuinfo_path,
        )


LinuxBackend = LinuxCpuBackend


__all__ = [
    "LINUX_LABEL",
    "NVIDIA_SMI_COMMAND",
    "NVIDIA_SMI_TIMEOUT_SECONDS",
    "PROC_CPUINFO_PATH",
    "PROC_VERSION_PATH",
    "SYSFS_CPU_ROOT",
    "UNKNOWN_LABEL",
    "WINDOWS_LABEL",
    "WSL_ENV_VAR",
    "WSL_LABEL",
    "CpuInfoEntry",
    "LinuxBackend",
    "LinuxCpuBackend",
    "detect_platform_label",
    "is_wsl",
    "parse_cpu_model_name",
    "parse_nvidia_smi_csv",
    "parse_nvidia_smi_gpus",
    "platform_label",
    "read_linux_cpu_cores",
    "read_linux_cpu_frequencies",
    "read_linux_cpu_name",
    "read_linux_nvidia_gpus",
    "read_nvidia_smi_gpus",
    "read_proc_cpuinfo",
    "read_sysfs_frequencies",
    "read_sysfs_frequency",
    "read_text",
    "read_wsl_gpus",
]
