"""On-demand OpenCode CLI/server adapter (never uses --auto by default)."""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class OpenCodeStatus:
    installed: bool
    binary: str
    version: str = ""


def detect_opencode() -> OpenCodeStatus:
    binary = shutil.which("opencode")
    if not binary:
        return OpenCodeStatus(installed=False, binary="")
    return OpenCodeStatus(installed=True, binary=binary)


def build_opencode_env(base_dir: Path | None = None) -> dict[str, str]:
    """Provide writable XDG directories so OpenCode works reliably in sandboxes."""
    env = dict(os.environ)
    if base_dir is not None:
        env["XDG_DATA_HOME"] = str(base_dir / "data")
        env["XDG_CONFIG_HOME"] = str(base_dir / "config")
        env["XDG_STATE_HOME"] = str(base_dir / "state")
        env["XDG_CACHE_HOME"] = str(base_dir / "cache")
    return env


def run_opencode_prompt(
    prompt: str,
    *,
    timeout: float = 60.0,
    xdg_base: Path | None = None,
) -> tuple[bool, str]:
    """Run OpenCode in non-interactive mode without --auto permission bypass."""
    status = detect_opencode()
    if not status.installed:
        return False, "opencode no está instalado en PATH."
    try:
        proc = subprocess.run(
            [status.binary, "run", prompt],
            capture_output=True,
            text=True,
            timeout=timeout,
            env=build_opencode_env(xdg_base),
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    if proc.returncode != 0:
        return False, (proc.stderr or proc.stdout).strip()
    return True, proc.stdout.strip()


__all__ = ["OpenCodeStatus", "build_opencode_env", "detect_opencode", "run_opencode_prompt"]
