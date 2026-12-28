"""On-demand adapters for Claude (API/CLI), Gemini (API), and Gemini CLI."""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass


@dataclass(frozen=True)
class ProviderStatus:
    name: str
    kind: str  # "api" | "cli"
    available: bool
    detail: str


def detect_providers() -> list[ProviderStatus]:
    """Report availability of optional external providers without making network calls."""
    claude_bin = shutil.which("claude")
    gemini_bin = shutil.which("gemini")
    opencode_bin = shutil.which("opencode")
    return [
        ProviderStatus(
            name="opencode",
            kind="cli",
            available=bool(opencode_bin),
            detail=opencode_bin or "No instalado",
        ),
        ProviderStatus(
            name="openrouter",
            kind="api",
            available=bool(os.environ.get("OPENROUTER_API_KEY", "").strip()),
            detail="OPENROUTER_API_KEY presente"
            if os.environ.get("OPENROUTER_API_KEY", "").strip()
            else "Requiere OPENROUTER_API_KEY",
        ),
        ProviderStatus(
            name="claude-cli",
            kind="cli",
            available=bool(claude_bin),
            detail=claude_bin or "No instalado",
        ),
        ProviderStatus(
            name="claude-api",
            kind="api",
            available=bool(os.environ.get("ANTHROPIC_API_KEY", "").strip()),
            detail="ANTHROPIC_API_KEY presente"
            if os.environ.get("ANTHROPIC_API_KEY", "").strip()
            else "Requiere ANTHROPIC_API_KEY",
        ),
        ProviderStatus(
            name="gemini-api",
            kind="api",
            available=bool(
                os.environ.get("GEMINI_API_KEY", "").strip()
                or os.environ.get("GOOGLE_API_KEY", "").strip()
            ),
            detail="GEMINI_API_KEY/GOOGLE_API_KEY presente"
            if (
                os.environ.get("GEMINI_API_KEY", "").strip()
                or os.environ.get("GOOGLE_API_KEY", "").strip()
            )
            else "Requiere GEMINI_API_KEY",
        ),
        ProviderStatus(
            name="gemini-cli",
            kind="cli",
            available=bool(gemini_bin),
            detail=gemini_bin or "No instalado",
        ),
    ]


def run_claude_cli(prompt: str, *, timeout: float = 60.0) -> tuple[bool, str]:
    """Invoke Claude Code CLI in non-interactive print mode without bypassing permissions."""
    binary = shutil.which("claude")
    if not binary:
        return False, "claude CLI no está instalada en PATH."
    try:
        proc = subprocess.run(
            [binary, "-p", prompt],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    if proc.returncode != 0:
        return False, (proc.stderr or proc.stdout).strip()
    return True, proc.stdout.strip()


def run_gemini_cli(prompt: str, *, timeout: float = 60.0) -> tuple[bool, str]:
    """Invoke Gemini CLI in sandboxed headless mode."""
    binary = shutil.which("gemini")
    if not binary:
        return False, "gemini CLI no está instalada en PATH."
    try:
        proc = subprocess.run(
            [binary, "-p", prompt, "--sandbox", "--output-format", "json"],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    if proc.returncode != 0:
        return False, (proc.stderr or proc.stdout).strip()
    return True, proc.stdout.strip()


__all__ = ["ProviderStatus", "detect_providers", "run_claude_cli", "run_gemini_cli"]
