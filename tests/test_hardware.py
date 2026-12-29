"""Tests for hardware detection and auto-tuning profiles."""

from __future__ import annotations

import os
from pathlib import Path

from seyran.config import load_runtime
from seyran.hardware.detector import DiskInfo, GpuInfo, HardwareReport, detect_hardware
from seyran.hardware.tuner import apply_tuning, recommend_profile


def _fake_report(
    *,
    ram_gb: float,
    free_disk_gb: float = 200.0,
    gpu: GpuInfo | None = None,
) -> HardwareReport:
    return HardwareReport(
        os_name="Darwin",
        os_release="27.2.1",
        machine="arm64",
        is_wsl=False,
        cpu_brand="Test CPU",
        cpu_cores_logical=8,
        cpu_cores_physical=8,
        ram_total_gb=ram_gb,
        ram_available_gb=ram_gb * 0.6,
        gpu=gpu
        or GpuInfo(vendor="apple", name="Test Metal", vram_gb=ram_gb, unified_memory=True, count=1),
        disk=DiskInfo(path="/", total_gb=460.0, free_gb=free_disk_gb),
    )


def test_detect_hardware_returns_valid_snapshot(tmp_path: Path) -> None:
    report = detect_hardware(tmp_path)
    assert report.cpu_cores_logical >= 1
    assert report.ram_total_gb > 0
    assert report.disk.total_gb > 0
    assert report.disk.free_gb >= 0


def test_recommend_minimal_profile_for_8gb() -> None:
    profile = recommend_profile(_fake_report(ram_gb=8.0))
    assert profile.profile_id == "minimal-8gb"
    assert profile.max_concurrency == 1
    assert profile.context_length == 2048
    assert profile.enable_extra_embeddings is False
    assert profile.enable_concurrent_vision is False
    assert profile.enable_background_workers is False


def test_recommend_balanced_profile_for_16gb() -> None:
    profile = recommend_profile(_fake_report(ram_gb=16.0))
    assert profile.profile_id == "balanced-16gb"
    assert "7b" in profile.ollama_model
    assert profile.enable_extra_embeddings is False
    assert profile.enable_concurrent_vision is False
    assert profile.enable_background_workers is False
    assert profile.enable_voice_preload is False


def test_recommend_balanced_profile_prefers_smaller_model_with_voice() -> None:
    profile = recommend_profile(_fake_report(ram_gb=16.0), prefer_voice=True)
    assert profile.profile_id == "balanced-16gb"
    assert "3b" in profile.ollama_model


def test_recommend_performance_profile_for_32gb() -> None:
    profile = recommend_profile(_fake_report(ram_gb=32.0))
    assert profile.profile_id == "performance-32gb+"
    assert profile.max_concurrency == 2
    assert profile.context_length == 16384


def test_low_disk_triggers_warning() -> None:
    profile = recommend_profile(_fake_report(ram_gb=16.0, free_disk_gb=8.0))
    assert any("Espacio libre bajo" in w for w in profile.warnings)
    assert "3b" in profile.ollama_model


def test_apply_tuning_persists_runtime(tmp_path: Path) -> None:
    profile = recommend_profile(_fake_report(ram_gb=16.0))
    out = apply_tuning(profile, home=tmp_path)
    assert out.is_file()
    if os.name == "posix":
        assert (out.stat().st_mode & 0o777) == 0o600
    runtime = load_runtime(tmp_path)
    assert runtime.hardware_profile == "balanced-16gb"
    assert runtime.context_length == 4096


def test_recommend_ollama_tag_matches_resources() -> None:
    from seyran.hardware.ollama_bootstrap import recommend_ollama_tag  # noqa: PLC0415

    assert recommend_ollama_tag(_fake_report(ram_gb=8.0)) == "qwen2.5:3b"
    assert recommend_ollama_tag(_fake_report(ram_gb=16.0, free_disk_gb=8.0)) == "qwen2.5:3b"
    assert recommend_ollama_tag(_fake_report(ram_gb=16.0, free_disk_gb=100.0)) == "qwen2.5:7b"
    assert recommend_ollama_tag(_fake_report(ram_gb=32.0, free_disk_gb=100.0)) == "qwen2.5:14b"
