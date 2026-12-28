"""Dynamic connector builder for `seyran connect <provider|url>`."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from seyran.paths import get_repo_root, get_self_improve_dir

_SLUG_RE = re.compile(r"^[a-z][a-z0-9_-]{1,40}$")
_RISKY_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("subprocess_shell_true", re.compile(r"shell\s*=\s*True")),
    ("eval_exec", re.compile(r"\b(?:eval|exec)\s*\(")),
    ("curl_pipe_sh", re.compile(r"curl\s+[^|\n]+\|\s*(?:ba)?sh")),
    ("hardcoded_secret", re.compile(r"\bsk-(?:ant-|or-v1-)?[A-Za-z0-9_-]{20,}")),
]


@dataclass(frozen=True)
class ConnectorProposal:
    """Generated connector scaffold awaiting human review and approval."""

    name: str
    target: str
    branch_name: str
    adapter_path: str
    env_var: str
    scan_findings: list[str] = field(default_factory=list)
    requires_human_confirmation: bool = True
    notes: str = ""


def sanitize_connector_name(raw: str) -> str:
    """Derive a safe lowercase Python identifier-like slug from provider or URL."""
    cleaned = raw.strip().lower()
    if "://" in cleaned:
        cleaned = cleaned.split("://", 1)[1].split("/", 1)[0]
    cleaned = re.sub(r"[^a-z0-9_-]+", "_", cleaned).strip("_-")
    if not cleaned or not cleaned[0].isalpha():
        cleaned = "conn_" + (cleaned or "custom")
    return cleaned[:40]


def scan_generated_code(code: str) -> list[str]:
    """Static safety scan for generated connector adapters."""
    hits: list[str] = []
    for label, pattern in _RISKY_PATTERNS:
        if pattern.search(code):
            hits.append(label)
    return hits


def build_connector_proposal(
    target: str,
    *,
    home: Path | None = None,
    write_draft: bool = True,
) -> ConnectorProposal:
    """Generate a safe on-demand connector draft outside main code until approved.

    Never embeds credentials in code or chat, never installs packages automatically,
    and requires explicit human confirmation before activation.
    """
    slug = sanitize_connector_name(target)
    if not _SLUG_RE.match(slug):
        raise ValueError(f"Nombre de conector inválido: '{slug}'.")
    env_var = f"{slug.upper().replace('-', '_')}_API_KEY"
    branch_name = f"connector/{slug}"
    draft_dir = get_self_improve_dir(home) / "connectors" / slug
    adapter_file = draft_dir / "adapter.py"

    template = f'''"""On-demand connector adapter draft for '{slug}'.

Source/target: {target}
Credentials: read strictly from environment variable {env_var} (never committed).
Status: DRAFT — requires human review before installing dependencies or enabling.
"""

from __future__ import annotations

import os


def is_configured() -> bool:
    """Return True when required local credential is present in environment."""
    return bool(os.environ.get("{env_var}", "").strip())


def describe() -> dict[str, str]:
    return {{
        "name": "{slug}",
        "target": "{target}",
        "env_var": "{env_var}",
        "mode": "on-demand",
    }}
'''
    findings = scan_generated_code(template)
    if write_draft:
        draft_dir.mkdir(parents=True, exist_ok=True)
        adapter_file.write_text(template, encoding="utf-8")

    return ConnectorProposal(
        name=slug,
        target=target,
        branch_name=branch_name,
        adapter_path=str(adapter_file),
        env_var=env_var,
        scan_findings=findings,
        requires_human_confirmation=True,
        notes=(
            f"Borrador creado fuera del núcleo ({adapter_file}). "
            f"Revisa permisos, red y licencia antes de mover a {get_repo_root() / 'integrations'}. "
            f"Configura credenciales solo vía variable de entorno {env_var}."
        ),
    )


__all__ = [
    "ConnectorProposal",
    "build_connector_proposal",
    "sanitize_connector_name",
    "scan_generated_code",
]
