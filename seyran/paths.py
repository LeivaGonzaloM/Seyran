"""Secure filesystem path helpers for Seyran runtime state.

All personal data, identity settings, channel allowlists, credentials,
session state, logs, and history live outside the repository under
``$SEYRAN_HOME`` (default: ``~/.seyran``).
"""

from __future__ import annotations

import os
from pathlib import Path

SEYRAN_HOME_ENV = "SEYRAN_HOME"


def get_seyran_home() -> Path:
    """Resolve the Seyran private home directory outside the repository."""
    raw = os.environ.get(SEYRAN_HOME_ENV, "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    return (Path.home() / ".seyran").resolve()


def ensure_secure_dir(path: Path) -> Path:
    """Create a directory with owner-only permissions on POSIX systems."""
    path.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        try:
            os.chmod(path, 0o700)
        except OSError:
            pass
    return path


def get_identity_path(home: Path | None = None) -> Path:
    return (home or get_seyran_home()) / "identity.toml"


def get_channels_path(home: Path | None = None) -> Path:
    return (home or get_seyran_home()) / "channels.toml"


def get_runtime_path(home: Path | None = None) -> Path:
    return (home or get_seyran_home()) / "runtime.toml"


def get_connectors_path(home: Path | None = None) -> Path:
    return (home or get_seyran_home()) / "connectors.toml"


def get_browser_policy_path(home: Path | None = None) -> Path:
    return (home or get_seyran_home()) / "browser.toml"


def get_agent_browser_config_path(home: Path | None = None) -> Path:
    return (home or get_seyran_home()) / "agent-browser.json"


def get_memory_dir(home: Path | None = None) -> Path:
    return (home or get_seyran_home()) / "memory"


def get_skills_state_path(home: Path | None = None) -> Path:
    return (home or get_seyran_home()) / "skills.toml"


def get_skills_install_dir(home: Path | None = None) -> Path:
    return (home or get_seyran_home()) / "skills"


def get_whatsapp_auth_dir(home: Path | None = None) -> Path:
    return (home or get_seyran_home()) / "whatsapp_auth"


def get_queue_dir(home: Path | None = None) -> Path:
    return (home or get_seyran_home()) / "queue"


def get_self_improve_dir(home: Path | None = None) -> Path:
    return (home or get_seyran_home()) / "self_improve"


def get_avatars_dir(home: Path | None = None) -> Path:
    return (home or get_seyran_home()) / "avatars"


def get_auth_path(home: Path | None = None) -> Path:
    return (home or get_seyran_home()) / "auth.toml"


def get_audio_dir(home: Path | None = None) -> Path:
    return (home or get_seyran_home()) / "audio"


def get_uploads_dir(home: Path | None = None) -> Path:
    return (home or get_seyran_home()) / "uploads"


def get_secrets_dir(home: Path | None = None) -> Path:
    return (home or get_seyran_home()) / "secrets"


def get_history_dir(home: Path | None = None) -> Path:
    return (home or get_seyran_home()) / "history"


def get_audit_log_path(home: Path | None = None) -> Path:
    return (home or get_seyran_home()) / "audit.jsonl"


def get_repo_root() -> Path:
    """Return the repository root when running from a source checkout."""
    return Path(__file__).resolve().parent.parent


def get_default_config_template() -> Path:
    return get_repo_root() / "config" / "seyran.toml"
