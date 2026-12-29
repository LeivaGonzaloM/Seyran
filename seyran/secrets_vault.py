"""Local-only credentials vault persisted outside the repo (0600).

Never echoes raw secret values back via API or logs. Values are loaded into
``os.environ`` at console startup and whenever updated through the modal.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from seyran.paths import ensure_secure_dir, get_seyran_home

KNOWN_SECRET_KEYS = (
    "OPENROUTER_API_KEY",
    "GEMINI_API_KEY",
    "ANTHROPIC_API_KEY",
    "OPENVIKING_API_KEY",
    "OPENVIKING_BASE_URL",
    "GROQ_API_KEY",
)

_ENV_LINE_RE = re.compile(r"^([A-Z][A-Z0-9_]*)=(.*)$")


def get_secrets_env_path(home: Path | None = None) -> Path:
    return (home or get_seyran_home()) / "secrets.env"


def _read_map(home: Path | None = None) -> dict[str, str]:
    path = get_secrets_env_path(home)
    if not path.is_file():
        return {}
    out: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        m = _ENV_LINE_RE.match(line.strip())
        if m:
            out[m.group(1)] = m.group(2)
    return out


def load_secrets_into_env(home: Path | None = None) -> int:
    """Load saved credentials from SEYRAN_HOME/secrets.env into os.environ."""
    data = _read_map(home)
    loaded = 0
    for key, val in data.items():
        if key in KNOWN_SECRET_KEYS and val and not os.environ.get(key):
            os.environ[key] = val
            loaded += 1
    return loaded


def get_secrets_status(home: Path | None = None) -> list[dict[str, object]]:
    """Return key names and whether each credential is configured (never values)."""
    saved = _read_map(home)
    items: list[dict[str, object]] = []
    for key in KNOWN_SECRET_KEYS:
        present = bool(os.environ.get(key, "").strip() or saved.get(key, "").strip())
        items.append({"key": key, "configured": present})
    return items


def save_secret(key: str, value: str, *, home: Path | None = None) -> None:
    """Save or clear a credential in SEYRAN_HOME/secrets.env (0600)."""
    norm_key = key.strip().upper()
    if norm_key not in KNOWN_SECRET_KEYS:
        raise ValueError(f"Clave no permitida: '{key}'.")
    clean_val = value.strip()
    if "\n" in clean_val or "\r" in clean_val:
        raise ValueError("El valor de la credencial no puede contener saltos de línea.")

    data = _read_map(home)
    if clean_val:
        data[norm_key] = clean_val
        os.environ[norm_key] = clean_val
    else:
        data.pop(norm_key, None)
        os.environ.pop(norm_key, None)

    path = get_secrets_env_path(home)
    ensure_secure_dir(path.parent)
    body = "".join(f"{k}={v}\n" for k, v in sorted(data.items()))
    path.write_text(body, encoding="utf-8")
    if os.name == "posix":
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass


__all__ = [
    "KNOWN_SECRET_KEYS",
    "get_secrets_env_path",
    "get_secrets_status",
    "load_secrets_into_env",
    "save_secret",
]
