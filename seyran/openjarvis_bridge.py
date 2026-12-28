"""Non-invasive integration bridge to the pinned OpenJarvis core."""

from __future__ import annotations

import importlib
import importlib.metadata
from dataclasses import dataclass
from typing import Any

from seyran import PINNED_OPENJARVIS_COMMIT, PINNED_OPENJARVIS_REPO


@dataclass(frozen=True)
class OpenJarvisStatus:
    """Snapshot of the installed OpenJarvis core without modifying it."""

    installed: bool
    version: str | None
    pinned_commit: str
    repo_url: str
    available_modules: list[str]
    error: str | None = None


_INSPECTED_MODULES = (
    "openjarvis.core.config",
    "openjarvis.prompt.builder",
    "openjarvis.engine",
    "openjarvis.memory",
    "openjarvis.skills",
    "openjarvis.speech",
    "openjarvis.channels",
    "openjarvis.server.app",
    "openjarvis.security",
    "openjarvis.sandbox",
)


def inspect_openjarvis() -> OpenJarvisStatus:
    """Inspect whether OpenJarvis is installed and which extension modules load."""
    try:
        version = importlib.metadata.version("OpenJarvis")
    except importlib.metadata.PackageNotFoundError:
        return OpenJarvisStatus(
            installed=False,
            version=None,
            pinned_commit=PINNED_OPENJARVIS_COMMIT,
            repo_url=PINNED_OPENJARVIS_REPO,
            available_modules=[],
            error=(
                "OpenJarvis no está instalado en este entorno. "
                "Instálalo con: uv sync --extra openjarvis"
            ),
        )

    available: list[str] = []
    for mod_name in _INSPECTED_MODULES:
        try:
            importlib.import_module(mod_name)
            available.append(mod_name)
        except Exception:
            continue

    return OpenJarvisStatus(
        installed=True,
        version=version,
        pinned_commit=PINNED_OPENJARVIS_COMMIT,
        repo_url=PINNED_OPENJARVIS_REPO,
        available_modules=available,
    )


def build_openjarvis_identity_payload(agent_name: str, system_prompt: str) -> dict[str, Any]:
    """Build a configuration snippet compatible with OpenJarvis SystemPromptBuilder."""
    return {
        "agent": {
            "name": agent_name,
            "default_system_prompt": system_prompt,
        }
    }
