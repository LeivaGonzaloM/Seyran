"""Cross-platform local hardware telemetry detector (no heavy dependencies)."""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import psutil


@dataclass(frozen=True)
class GpuInfo:
    """Detected GPU or unified-memory accelerator metadata."""

    vendor: str = "none"
    name: str = "unknown"
    vram_gb: float = 0.0
    unified_memory: bool = False
    count: int = 0


@dataclass(frozen=True)
class DiskInfo:
    """Free and total disk space for the target directory."""

    path: str
    total_gb: float
    free_gb: float


@dataclass(frozen=True)
class HardwareReport:
    """Complete local hardware snapshot used for tuning and diagnostics."""

    os_name: str
    os_release: str
    machine: str
    is_wsl: bool
    cpu_brand: str
    cpu_cores_logical: int
    cpu_cores_physical: int
    ram_total_gb: float
    ram_available_gb: float
    gpu: GpuInfo
    disk: DiskInfo


def _run_cmd(cmd: list[str], timeout: float = 5.0) -> str:
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        if proc.returncode != 0:
            return ""
        return proc.stdout.strip()
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return ""


def _detect_wsl() -> bool:
    if platform.system() != "Linux":
        return False
    release = platform.release().lower()
    if "microsoft" in release or "wsl" in release:
        return True
    try:
        return "microsoft" in Path("/proc/version").read_text(encoding="utf-8").lower()
    except OSError:
        return False


def _detect_cpu_brand() -> str:
    system = platform.system()
    if system == "Darwin":
        brand = _run_cmd(["sysctl", "-n", "machdep.cpu.brand_string"])
        if brand:
            return brand
    if system == "Linux":
        try:
            for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
                if line.lower().startswith("model name"):
                    return line.split(":", 1)[1].strip()
        except OSError:
            pass
    return platform.processor() or platform.machine() or "unknown"


def _detect_nvidia_gpu() -> GpuInfo | None:
    if not shutil.which("nvidia-smi"):
        return None
    raw = _run_cmd(
        [
            "nvidia-smi",
            "--query-gpu=name,memory.total,count",
            "--format=csv,noheader,nounits",
        ]
    )
    if not raw:
        return None
    try:
        parts = [item.strip() for item in raw.splitlines()[0].split(",")]
        return GpuInfo(
            vendor="nvidia",
            name=parts[0],
            vram_gb=round(float(parts[1]) / 1024.0, 1),
            unified_memory=False,
            count=int(parts[2]),
        )
    except (IndexError, ValueError):
        return None


def _detect_amd_gpu() -> GpuInfo | None:
    if not shutil.which("rocm-smi"):
        return None
    name_raw = _run_cmd(["rocm-smi", "--showproductname"])
    if not name_raw:
        return None
    name = name_raw.splitlines()[0].strip() or "AMD GPU"
    vram_gb = 0.0
    mem_raw = _run_cmd(["rocm-smi", "--showmeminfo", "vram"])
    for line in mem_raw.splitlines():
        if "Total Memory (B):" in line:
            try:
                vram_bytes = int(line.split(":", 1)[1].strip())
                vram_gb = round(vram_bytes / (1024**3), 1)
                break
            except ValueError:
                pass
    return GpuInfo(vendor="amd", name=name, vram_gb=vram_gb, unified_memory=False, count=1)


def _detect_gpu(cpu_brand: str, ram_total_gb: float) -> GpuInfo:
    nvidia = _detect_nvidia_gpu()
    if nvidia:
        return nvidia
    amd = _detect_amd_gpu()
    if amd:
        return amd
    if platform.system() == "Darwin" and platform.machine() == "arm64":
        return GpuInfo(
            vendor="apple",
            name=f"{cpu_brand} (Metal)",
            vram_gb=ram_total_gb,
            unified_memory=True,
            count=1,
        )
    return GpuInfo()


def detect_hardware(target_path: Path | None = None) -> HardwareReport:
    """Collect a local hardware snapshot without external network calls."""
    disk_target = (target_path or Path.home()).resolve()
    if not disk_target.exists():
        disk_target = Path(os.path.abspath(os.sep))
    mem = psutil.virtual_memory()
    disk_usage = psutil.disk_usage(str(disk_target))

    ram_total_gb = round(mem.total / (1024**3), 1)
    ram_available_gb = round(mem.available / (1024**3), 1)
    cpu_brand = _detect_cpu_brand()

    return HardwareReport(
        os_name=platform.system(),
        os_release=platform.mac_ver()[0] or platform.release(),
        machine=platform.machine(),
        is_wsl=_detect_wsl(),
        cpu_brand=cpu_brand,
        cpu_cores_logical=psutil.cpu_count(logical=True) or 1,
        cpu_cores_physical=psutil.cpu_count(logical=False) or 1,
        ram_total_gb=ram_total_gb,
        ram_available_gb=ram_available_gb,
        gpu=_detect_gpu(cpu_brand, ram_total_gb),
        disk=DiskInfo(
            path=str(disk_target),
            total_gb=round(disk_usage.total / (1024**3), 1),
            free_gb=round(disk_usage.free / (1024**3), 1),
        ),
    )
