"""Hardware-aware profile calculator and tuner."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from seyran.config import RuntimeConfig, save_runtime
from seyran.hardware.detector import HardwareReport


@dataclass(frozen=True)
class TuningProfile:
    """Recommended runtime configuration derived from detected hardware."""

    profile_id: str
    ollama_model: str
    quantization: str
    context_length: int
    max_concurrency: int
    enable_voice_preload: bool
    enable_extra_embeddings: bool
    enable_concurrent_vision: bool
    enable_background_workers: bool
    warnings: list[str]
    rationale: str


def recommend_profile(report: HardwareReport, *, prefer_voice: bool = False) -> TuningProfile:
    """Compute a safe local-first profile based on RAM, VRAM, and free disk."""
    warnings: list[str] = []
    if report.disk.free_gb < 15.0:
        warnings.append(
            f"Espacio libre bajo ({report.disk.free_gb:.1f} GB). "
            "Se recomienda usar modelos 3B Q4 y evitar descargar colecciones opcionales."
        )

    ram = report.ram_total_gb
    discrete_vram = (
        report.gpu.vram_gb
        if report.gpu.vendor in {"nvidia", "amd"} and not report.gpu.unified_memory
        else 0.0
    )
    effective_capacity = max(ram, discrete_vram) if discrete_vram >= 24.0 else ram

    if effective_capacity < 12.0:
        warnings.append(
            "Margen de memoria ajustado (<12 GB): embeddings extra, visión simultánea "
            "y workers en segundo plano desactivados."
        )
        return TuningProfile(
            profile_id="minimal-8gb",
            ollama_model="qwen2.5:3b-instruct-q4_K_M",
            quantization="Q4_K_M",
            context_length=2048,
            max_concurrency=1,
            enable_voice_preload=False,
            enable_extra_embeddings=False,
            enable_concurrent_vision=False,
            enable_background_workers=False,
            warnings=warnings,
            rationale="Perfil conservador para equipos con RAM limitada.",
        )

    if effective_capacity < 28.0:
        model = (
            "qwen2.5:3b-instruct-q4_K_M"
            if prefer_voice or report.disk.free_gb < 10.0
            else "qwen2.5:7b-instruct-q4_K_M"
        )
        warnings.append(
            "Equipo en margen de 16 GB: servicios pesados (embeddings extra, visión simultánea, "
            "workers en segundo plano) desactivados por defecto."
        )
        return TuningProfile(
            profile_id="balanced-16gb",
            ollama_model=model,
            quantization="Q4_K_M",
            context_length=4096,
            max_concurrency=1,
            enable_voice_preload=False,
            enable_extra_embeddings=False,
            enable_concurrent_vision=False,
            enable_background_workers=False,
            warnings=warnings,
            rationale=(
                "Perfil equilibrado para 16 GB de RAM/memoria unificada con carga perezosa "
                "de voz y concurrencia=1."
            ),
        )

    return TuningProfile(
        profile_id="performance-32gb+",
        ollama_model="qwen2.5:14b-instruct-q4_K_M",
        quantization="Q4_K_M",
        context_length=16384,
        max_concurrency=2,
        enable_voice_preload=True,
        enable_extra_embeddings=True,
        enable_concurrent_vision=False,
        enable_background_workers=True,
        warnings=warnings,
        rationale="Perfil de alto margen (>=32 GB RAM / VRAM dedicada).",
    )


def profile_to_runtime_config(
    profile: TuningProfile, ollama_host: str = "http://127.0.0.1:11434"
) -> RuntimeConfig:
    """Convert a TuningProfile into a persistable RuntimeConfig."""
    return RuntimeConfig(
        mode="local-first",
        hardware_profile=profile.profile_id,
        ollama_host=ollama_host,
        model=profile.ollama_model,
        quantization=profile.quantization,
        context_length=profile.context_length,
        max_concurrency=profile.max_concurrency,
        enable_voice_preload=profile.enable_voice_preload,
        enable_extra_embeddings=profile.enable_extra_embeddings,
        enable_concurrent_vision=profile.enable_concurrent_vision,
        enable_background_workers=profile.enable_background_workers,
    )


def apply_tuning(
    profile: TuningProfile,
    *,
    home: Path | None = None,
    ollama_host: str = "http://127.0.0.1:11434",
) -> Path:
    """Persist the computed tuning profile to SEYRAN_HOME/runtime.toml."""
    return save_runtime(profile_to_runtime_config(profile, ollama_host=ollama_host), home=home)
