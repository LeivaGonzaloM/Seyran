"""Local JSONL conversation history stored outside the repository."""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from seyran.paths import ensure_secure_dir, get_history_dir

_SESSION_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
DEFAULT_SESSION_ID = "default"


@dataclass(frozen=True)
class HistoryEntry:
    """Single persisted conversation turn."""

    role: str
    content: str
    timestamp: str
    model: str = ""
    audio_file: str = ""
    attachment_file: str = ""
    attachment_name: str = ""
    attachment_mime: str = ""


def validate_session_id(session_id: str) -> str:
    """Validate session identifiers to prevent path traversal."""
    cleaned = session_id.strip() or DEFAULT_SESSION_ID
    if not _SESSION_ID_RE.match(cleaned):
        raise ValueError(
            f"Identificador de sesión inválido '{session_id}'. "
            "Usa solo letras, números, '-' o '_' (máximo 64 caracteres)."
        )
    return cleaned


def _session_path(session_id: str, home: Path | None = None) -> Path:
    safe_id = validate_session_id(session_id)
    history_dir = ensure_secure_dir(get_history_dir(home))
    return history_dir / f"{safe_id}.jsonl"


def append_message(
    session_id: str,
    role: str,
    content: str,
    *,
    model: str = "",
    audio_file: str = "",
    attachment_file: str = "",
    attachment_name: str = "",
    attachment_mime: str = "",
    home: Path | None = None,
) -> HistoryEntry:
    """Append a single message to a local JSONL session file."""
    if role not in {"user", "assistant", "system"}:
        raise ValueError(f"Invalid role: {role}")
    entry = HistoryEntry(
        role=role,
        content=content,
        timestamp=datetime.now(timezone.utc).isoformat(),
        model=model,
        audio_file=audio_file,
        attachment_file=attachment_file,
        attachment_name=attachment_name,
        attachment_mime=attachment_mime,
    )
    path = _session_path(session_id, home=home)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(asdict(entry), ensure_ascii=False) + "\n")
    if os.name == "posix":
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    return entry


def load_messages(
    session_id: str = DEFAULT_SESSION_ID,
    *,
    limit: int | None = None,
    home: Path | None = None,
) -> list[HistoryEntry]:
    """Read messages from a local session JSONL file."""
    path = _session_path(session_id, home=home)
    if not path.is_file():
        return []
    entries: list[HistoryEntry] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(raw, dict) and "role" in raw and "content" in raw:
            entries.append(
                HistoryEntry(
                    role=str(raw["role"]),
                    content=str(raw["content"]),
                    timestamp=str(raw.get("timestamp", "")),
                    model=str(raw.get("model", "")),
                    audio_file=str(raw.get("audio_file", "")),
                    attachment_file=str(raw.get("attachment_file", "")),
                    attachment_name=str(raw.get("attachment_name", "")),
                    attachment_mime=str(raw.get("attachment_mime", "")),
                )
            )
    if limit is not None and limit > 0:
        return entries[-limit:]
    return entries


def list_sessions(home: Path | None = None) -> list[str]:
    """List persisted session IDs sorted by name."""
    history_dir = get_history_dir(home)
    if not history_dir.is_dir():
        return []
    return sorted(p.stem for p in history_dir.glob("*.jsonl") if _SESSION_ID_RE.match(p.stem))


def clear_session(session_id: str = DEFAULT_SESSION_ID, *, home: Path | None = None) -> bool:
    """Remove a local session file if it exists."""
    path = _session_path(session_id, home=home)
    if path.is_file():
        path.unlink()
        return True
    return False
