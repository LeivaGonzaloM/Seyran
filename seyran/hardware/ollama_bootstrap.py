"""Automatic local Ollama detection, daemon startup, and hardware-sized model pull."""

from __future__ import annotations

import shutil
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from seyran.hardware.detector import HardwareReport, detect_hardware
from seyran.llm_client import check_ollama, is_local_url


def recommend_ollama_tag(report: HardwareReport) -> str:
    """Pick a widely available Ollama model tag sized for this machine."""
    if report.disk.free_gb < 15.0 or report.ram_total_gb < 12.0:
        return "qwen2.5:3b"
    if report.ram_total_gb < 28.0:
        return "qwen2.5:7b"
    return "qwen2.5:14b"


@dataclass
class BootstrapState:
    status: str = "idle"  # idle | starting | pulling | ready | missing_binary | error
    target_model: str = ""
    last_message: str = ""
    error: str = ""


class OllamaBootstrapper:
    """Coordinates non-blocking auto-start and model provisioning for local Ollama."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._state = BootstrapState()

    def status(self, host: str = "http://127.0.0.1:11434") -> dict[str, Any]:
        live = check_ollama(host, timeout=1.5)
        with self._lock:
            return {
                "binary_installed": bool(shutil.which("ollama")),
                "reachable": live.reachable,
                "models": live.models,
                "status": "ready" if (live.reachable and live.models) else self._state.status,
                "target_model": self._state.target_model,
                "last_message": self._state.last_message,
                "error": self._state.error,
            }

    def ensure_running(
        self,
        host: str = "http://127.0.0.1:11434",
        *,
        wait_seconds: float = 6.0,
    ) -> bool:
        """Start `ollama serve` automatically if a local Ollama binary is installed."""
        if not is_local_url(host):
            return False
        if check_ollama(host, timeout=1.5).reachable:
            return True
        binary = shutil.which("ollama")
        if not binary:
            with self._lock:
                self._state.status = "missing_binary"
                self._state.error = (
                    "Ollama no está instalado. Instálalo desde https://ollama.com "
                    "o con `brew install ollama` (macOS)."
                )
            return False

        with self._lock:
            self._state.status = "starting"
            self._state.last_message = "Iniciando servidor local de Ollama…"
            self._state.error = ""

        try:
            subprocess.Popen(
                [binary, "serve"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError as exc:
            with self._lock:
                self._state.status = "error"
                self._state.error = f"No se pudo iniciar Ollama: {exc}"
            return False

        deadline = time.monotonic() + wait_seconds
        while time.monotonic() < deadline:
            if check_ollama(host, timeout=1.0).reachable:
                return True
            time.sleep(0.4)
        return check_ollama(host, timeout=1.5).reachable

    def ensure_async(
        self,
        host: str = "http://127.0.0.1:11434",
        *,
        home: Path | None = None,
    ) -> dict[str, Any]:
        """Start Ollama and, if no models exist, pull one sized to system resources."""

        def _worker() -> None:
            ok = self.ensure_running(host)
            if not ok:
                return
            live = check_ollama(host, timeout=2.0)
            if live.models:
                with self._lock:
                    self._state.status = "ready"
                    self._state.target_model = live.models[0]
                    self._state.last_message = f"Ollama activo con {live.models[0]}."
                    self._state.error = ""
                return

            report = detect_hardware(home)
            tag = recommend_ollama_tag(report)
            binary = shutil.which("ollama")
            if not binary:
                return
            with self._lock:
                self._state.status = "pulling"
                self._state.target_model = tag
                self._state.last_message = (
                    f"No hay modelos locales. Descargando {tag} acorde a "
                    f"{report.ram_total_gb:.0f} GB RAM…"
                )
            proc = subprocess.run(
                [binary, "pull", tag],
                capture_output=True,
                text=True,
                check=False,
            )
            with self._lock:
                if proc.returncode == 0:
                    self._state.status = "ready"
                    self._state.last_message = f"Modelo local {tag} listo."
                    self._state.error = ""
                else:
                    self._state.status = "error"
                    self._state.error = (proc.stderr or proc.stdout).strip()[:300]

        threading.Thread(target=_worker, daemon=True).start()
        return self.status(host)


OLLAMA_BOOTSTRAPPER = OllamaBootstrapper()

__all__ = ["BootstrapState", "OLLAMA_BOOTSTRAPPER", "recommend_ollama_tag"]
