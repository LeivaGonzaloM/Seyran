"""Security guardrails, human-confirmation policies, and local audit logging."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from seyran.paths import ensure_secure_dir, get_audit_log_path

SENSITIVE_ACTIONS = frozenset(
    {
        "delete_files",
        "install_packages",
        "send_external_data",
        "publish",
        "purchase",
        "use_credentials",
        "enable_security_profile",
        "apply_self_improvement",
    }
)


def requires_confirmation(action: str) -> bool:
    """Return True if an action requires explicit human confirmation."""
    return action.strip().lower() in SENSITIVE_ACTIONS


def append_audit_event(
    event_type: str,
    detail: dict[str, Any],
    *,
    home: Path | None = None,
) -> Path:
    """Append a structured audit event to SEYRAN_HOME/audit.jsonl (0600)."""
    log_path = get_audit_log_path(home)
    ensure_secure_dir(log_path.parent)
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event_type": event_type,
        "detail": detail,
    }
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    if os.name == "posix":
        try:
            os.chmod(log_path, 0o600)
        except OSError:
            pass
    return log_path


def read_audit_events(*, limit: int = 50, home: Path | None = None) -> list[dict[str, Any]]:
    log_path = get_audit_log_path(home)
    if not log_path.is_file():
        return []
    events: list[dict[str, Any]] = []
    for line in log_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(raw, dict):
            events.append(raw)
    return events[-limit:]


def audit_localhost_binding(host: str) -> tuple[bool, str]:
    """Verify a service bind host is strictly loopback."""
    norm = host.strip().lower()
    if norm in {"127.0.0.1", "localhost", "::1"}:
        return True, f"Enlace seguro en loopback ({norm})."
    return False, f"ALERTA: '{host}' expone el servicio fuera de localhost."


__all__ = [
    "SENSITIVE_ACTIONS",
    "append_audit_event",
    "audit_localhost_binding",
    "read_audit_events",
    "requires_confirmation",
]
