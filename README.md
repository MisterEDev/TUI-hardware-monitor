# hw-tui

Cross-platform terminal hardware monitor for live per-core CPU and GPU telemetry, built with Textual.

## Requirements

- Python 3.10+
- Optional NVIDIA telemetry: a working NVIDIA driver plus the `nvidia` extra (`nvidia-ml-py`). On WSL2, a working `nvidia-smi` is used as a fallback when NVML is unavailable.

## Install & Run

### Windows (PowerShell)

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e .
# Optional NVIDIA telemetry:
python -m pip install -e ".[nvidia]"
hw-tui
```

### Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
# Optional NVIDIA telemetry:
python -m pip install -e ".[nvidia]"
hw-tui
```

### WSL

Use the same commands as Linux inside your WSL distribution:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[nvidia]"
hw-tui
```

Install the NVIDIA driver on the Windows host with WSL support enabled; `hw-tui` probes NVML first and falls back to `nvidia-smi` when NVML is unavailable.

## Controls

`p` pause/resume · `[` / `]` refresh interval · `e` export snapshot · `q` quit
