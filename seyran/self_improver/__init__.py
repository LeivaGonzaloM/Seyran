"""Controlled ingestion and human-approved self-improvement with rollback."""

from __future__ import annotations

import json
import os
import re
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from integrations.browser import BrowserPolicy, fetch_page_snapshot
from integrations.browser.policy import scan_prompt_injection, wrap_untrusted_web_content
from seyran.connector_builder import scan_generated_code
from seyran.paths import ensure_secure_dir, get_self_improve_dir
from seyran.security import append_audit_event

_MAX_INGEST_BYTES = 512_000
_PROPOSAL_ID_RE = re.compile(r"^[a-f0-9]{8,16}$")


@dataclass(frozen=True)
class IngestResult:
    """Result of ingesting a local file or URL strictly as untrusted data."""

    ok: bool
    source: str
    artifact_path: str = ""
    injection_warnings: list[str] = field(default_factory=list)
    truncated: bool = False
    error: str | None = None


@dataclass(frozen=True)
class ImprovementProposal:
    """Tracked self-improvement diff/proposal awaiting human confirmation."""

    proposal_id: str
    title: str
    kind: str  # "rule" | "prompt" | "connector" | "skill" | "dependency"
    branch_name: str
    artifact_path: str
    status: str  # "pending_review" | "rolled_back"
    scan_findings: list[str] = field(default_factory=list)
    created_at: str = ""


def _history_file(home: Path | None = None) -> Path:
    base = ensure_secure_dir(get_self_improve_dir(home))
    return base / "proposals.jsonl"


def ingest_resource(
    source: str,
    *,
    browser_policy: BrowserPolicy | None = None,
    home: Path | None = None,
) -> IngestResult:
    """Ingest a URL or local file into SEYRAN_HOME/self_improve/ingested/ as untrusted data."""
    raw_src = source.strip()
    ingested_dir = ensure_secure_dir(get_self_improve_dir(home) / "ingested")
    if raw_src.startswith(("http://", "https://")):
        policy = browser_policy or BrowserPolicy()
        fetched = fetch_page_snapshot(raw_src, policy=policy, home=home)
        if not fetched.ok:
            return IngestResult(ok=False, source=raw_src, error=fetched.error)
        out_file = ingested_dir / f"{uuid.uuid4().hex[:10]}.txt"
        out_file.write_text(fetched.wrapped_content, encoding="utf-8")
        if os.name == "posix":
            os.chmod(out_file, 0o600)
        append_audit_event(
            "ingest_url",
            {"source": raw_src, "warnings": fetched.injection_warnings, "file": str(out_file)},
            home=home,
        )
        return IngestResult(
            ok=True,
            source=raw_src,
            artifact_path=str(out_file),
            injection_warnings=fetched.injection_warnings,
            truncated=fetched.truncated,
        )

    local_path = Path(raw_src).expanduser().resolve()
    if not local_path.is_file():
        return IngestResult(ok=False, source=raw_src, error=f"Archivo no encontrado: {local_path}")
    data = local_path.read_bytes()[:_MAX_INGEST_BYTES].decode("utf-8", errors="replace")
    wrapped = wrap_untrusted_web_content(f"file://{local_path}", data, max_chars=24000)
    out_file = ingested_dir / f"{uuid.uuid4().hex[:10]}.txt"
    out_file.write_text(wrapped.wrapped_text, encoding="utf-8")
    if os.name == "posix":
        os.chmod(out_file, 0o600)
    append_audit_event(
        "ingest_file",
        {"source": str(local_path), "warnings": wrapped.injection_warnings, "file": str(out_file)},
        home=home,
    )
    return IngestResult(
        ok=True,
        source=str(local_path),
        artifact_path=str(out_file),
        injection_warnings=wrapped.injection_warnings,
        truncated=wrapped.truncated,
    )


def propose_improvement(
    title: str,
    diff_content: str,
    *,
    kind: str = "rule",
    home: Path | None = None,
) -> ImprovementProposal:
    """Record a self-improvement proposal artifact with static scanning (never auto-applies)."""
    pid = uuid.uuid4().hex[:12]
    prop_dir = ensure_secure_dir(get_self_improve_dir(home) / "proposals")
    artifact = prop_dir / f"{pid}.patch"
    artifact.write_text(diff_content, encoding="utf-8")
    if os.name == "posix":
        os.chmod(artifact, 0o600)

    findings = scan_generated_code(diff_content) + scan_prompt_injection(diff_content)
    proposal = ImprovementProposal(
        proposal_id=pid,
        title=title.strip(),
        kind=kind.strip().lower(),
        branch_name=f"self-improve/{pid}",
        artifact_path=str(artifact),
        status="pending_review",
        scan_findings=findings,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    with _history_file(home).open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(asdict(proposal), ensure_ascii=False) + "\n")
    append_audit_event(
        "self_improve_proposed",
        {"proposal_id": pid, "kind": proposal.kind, "findings": findings},
        home=home,
    )
    return proposal


def list_proposals(*, home: Path | None = None) -> list[ImprovementProposal]:
    hfile = _history_file(home)
    if not hfile.is_file():
        return []
    out: list[ImprovementProposal] = []
    for line in hfile.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        raw = json.loads(line)
        out.append(ImprovementProposal(**raw))
    return out


def rollback_proposal(proposal_id: str, *, home: Path | None = None) -> bool:
    """Revert/mark a self-improvement proposal as rolled back and delete its draft artifact."""
    pid = proposal_id.strip().lower()
    if not _PROPOSAL_ID_RE.match(pid):
        raise ValueError(f"ID de propuesta inválido: '{proposal_id}'.")
    proposals = list_proposals(home=home)
    found = False
    updated: list[ImprovementProposal] = []
    for item in proposals:
        if item.proposal_id == pid:
            found = True
            art = Path(item.artifact_path)
            if art.is_file():
                art.unlink()
            updated.append(ImprovementProposal(**{**asdict(item), "status": "rolled_back"}))
        else:
            updated.append(item)
    if not found:
        return False
    hfile = _history_file(home)
    hfile.write_text(
        "".join(json.dumps(asdict(p), ensure_ascii=False) + "\n" for p in updated),
        encoding="utf-8",
    )
    append_audit_event("self_improve_rollback", {"proposal_id": pid}, home=home)
    return True


__all__ = [
    "ImprovementProposal",
    "IngestResult",
    "ingest_resource",
    "list_proposals",
    "propose_improvement",
    "rollback_proposal",
]
