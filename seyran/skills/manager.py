"""Lockfile-driven skills manager with progressive disclosure and isolated venv paths."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from pydantic import BaseModel, Field

from seyran.config import read_toml, write_secure_toml
from seyran.paths import get_repo_root, get_skills_install_dir, get_skills_state_path

KNOWN_PROFILES = ("core", "engineering", "science", "security", "design")
_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n?", re.DOTALL)


class SkillLockEntry(BaseModel):
    """Single locked external skill collection entry from skills/skills.lock."""

    id: str
    profile: str
    enabled_by_default: bool = False
    repo: str
    commit: str
    tag: str = ""
    subpath: str = "skills"
    license: str
    sha256: str | None = None
    install_status: str = "not_installed"
    requires_authorization_confirmation: bool = False


class SkillsState(BaseModel):
    """Active skills profiles persisted outside the repository."""

    active_profiles: list[str] = Field(default_factory=lambda: ["core"])
    max_index_tokens: int = Field(default=1200, ge=200, le=8000)
    security_authorization_confirmed: bool = False


def get_lockfile_path() -> Path:
    return get_repo_root() / "skills" / "skills.lock"


def load_lockfile(lock_path: Path | None = None) -> list[SkillLockEntry]:
    """Load verified skill entries from skills/skills.lock."""
    target = lock_path or get_lockfile_path()
    data = json.loads(target.read_text(encoding="utf-8"))
    entries = data.get("entries", [])
    return [SkillLockEntry.model_validate(item) for item in entries]


def load_skills_state(home: Path | None = None) -> SkillsState:
    data = read_toml(get_skills_state_path(home))
    if not data:
        return SkillsState()
    return SkillsState.model_validate(data)


def save_skills_state(state: SkillsState, home: Path | None = None) -> Path:
    return write_secure_toml(get_skills_state_path(home), state.model_dump())


def enable_profile(
    profile: str,
    *,
    confirm_authorized_defensive: bool = False,
    home: Path | None = None,
) -> SkillsState:
    """Enable a skills profile; security requires explicit authorization confirmation."""
    norm = profile.strip().lower()
    if norm not in KNOWN_PROFILES:
        raise ValueError(f"Perfil desconocido '{profile}'. Opciones: {', '.join(KNOWN_PROFILES)}.")
    state = load_skills_state(home)
    if norm == "security" and not confirm_authorized_defensive:
        raise PermissionError(
            "El perfil 'security' está desactivado por defecto. "
            "Requiere confirmación explícita de uso defensivo autorizado sobre objetivos propios "
            "(--confirm-authorized-defensive)."
        )
    if norm == "security":
        state.security_authorization_confirmed = True
    if norm not in state.active_profiles:
        state.active_profiles.append(norm)
    save_skills_state(state, home=home)
    return state


def disable_profile(profile: str, *, home: Path | None = None) -> SkillsState:
    """Disable a skills profile (core stays active unless explicitly removed)."""
    norm = profile.strip().lower()
    state = load_skills_state(home)
    state.active_profiles = [p for p in state.active_profiles if p != norm]
    if norm == "security":
        state.security_authorization_confirmed = False
    save_skills_state(state, home=home)
    return state


def get_profile_venv_path(profile: str, *, home: Path | None = None) -> Path:
    """Return the isolated venv location for heavy profile dependencies."""
    return get_skills_install_dir(home) / "venvs" / profile.strip().lower()


def verify_file_sha256(path: Path, expected_sha256: str) -> bool:
    """Verify SHA-256 digest of a downloaded skill archive or manifest."""
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return digest.lower() == expected_sha256.strip().lower()


def _extract_frontmatter_summary(text: str) -> dict[str, str]:
    match = _FRONTMATTER_RE.match(text)
    if not match:
        return {}
    summary: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            summary[k.strip().lower()] = v.strip().strip('"').strip("'")
    return summary


def build_progressive_index(
    *,
    home: Path | None = None,
    lock_path: Path | None = None,
    max_tokens: int | None = None,
) -> tuple[str, int]:
    """Build a compact skill index for active profiles within a token budget."""
    state = load_skills_state(home)
    budget = max_tokens or state.max_index_tokens
    max_chars = budget * 4  # conservative char-to-token ratio
    entries = load_lockfile(lock_path)
    active = set(state.active_profiles)
    lines = ["# Active Skills Index (progressive disclosure — load SKILL.md on demand)"]
    used = len(lines[0])
    included = 0
    for entry in entries:
        if entry.profile not in active:
            continue
        if entry.profile == "security" and not state.security_authorization_confirmed:
            continue
        note = " [defensive/authorized]" if entry.profile == "security" else ""
        line = (
            f"- {entry.id} ({entry.profile}{note}) "
            f"| license={entry.license} | pin={entry.commit[:10]} | status={entry.install_status}"
        )
        if used + len(line) + 1 > max_chars:
            lines.append("...[índice truncado por tope de contexto]...")
            break
        lines.append(line)
        used += len(line) + 1
        included += 1
    return "\n".join(lines), included


def install_skill_from_lock(
    skill_id: str,
    *,
    home: Path | None = None,
    confirm_authorized_defensive: bool = False,
) -> Path:
    """Shallow-clone a locked skill repository outside the Git repo into SEYRAN_HOME."""
    import subprocess  # noqa: PLC0415

    entries = {e.id: e for e in load_lockfile()}
    if skill_id not in entries:
        raise ValueError(f"Skill '{skill_id}' no existe en skills/skills.lock.")
    entry = entries[skill_id]
    if entry.requires_authorization_confirmation and not confirm_authorized_defensive:
        raise PermissionError(
            f"La skill '{skill_id}' requiere confirmación explícita "
            "(--confirm-authorized-defensive)."
        )
    dest = get_skills_install_dir(home) / "installed" / entry.id
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        subprocess.run(
            ["git", "clone", "--depth", "1", entry.repo, str(dest)],
            check=True,
            capture_output=True,
            text=True,
        )
    return dest


_GITHUB_REPO_RE = re.compile(
    r"^https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$"
)


def install_github_resource(
    repo_url: str,
    *,
    kind: str = "skill",
    home: Path | None = None,
) -> dict[str, object]:
    """Validate and shallow-clone an external GitHub skill or MCP app outside the repo."""
    import subprocess  # noqa: PLC0415

    cleaned = repo_url.strip()
    match = _GITHUB_REPO_RE.match(cleaned)
    if not match:
        raise ValueError(
            "URL inválida. Usa un repositorio HTTPS de GitHub: https://github.com/usuario/repo"
        )
    owner, repo = match.group(1), match.group(2)
    norm_kind = "mcp" if kind.strip().lower() == "mcp" else "skill"
    subdir = "mcp" if norm_kind == "mcp" else "installed"
    dest = get_skills_install_dir(home) / subdir / repo
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        subprocess.run(
            ["git", "clone", "--depth", "1", f"https://github.com/{owner}/{repo}.git", str(dest)],
            check=True,
            capture_output=True,
            text=True,
        )
    has_skill_md = (dest / "SKILL.md").is_file() or any(dest.glob("skills/*/SKILL.md"))
    has_package_json = (dest / "package.json").is_file()
    has_pyproject = (dest / "pyproject.toml").is_file()
    return {
        "id": repo,
        "owner": owner,
        "kind": norm_kind,
        "repo": f"https://github.com/{owner}/{repo}",
        "path": str(dest),
        "has_skill_md": has_skill_md,
        "has_package_json": has_package_json,
        "has_pyproject": has_pyproject,
    }


def list_installed_resources(*, home: Path | None = None) -> list[dict[str, object]]:
    """List installed skills and MCP apps under SEYRAN_HOME/skills/."""
    base = get_skills_install_dir(home)
    items: list[dict[str, object]] = []
    for norm_kind, subdir in (("skill", "installed"), ("mcp", "mcp")):
        root = base / subdir
        if not root.is_dir():
            continue
        for child in sorted(root.iterdir()):
            if not child.is_dir():
                continue
            items.append(
                {
                    "id": child.name,
                    "kind": norm_kind,
                    "path": str(child),
                    "has_skill_md": (child / "SKILL.md").is_file()
                    or any(child.glob("skills/*/SKILL.md")),
                    "has_package_json": (child / "package.json").is_file(),
                    "has_pyproject": (child / "pyproject.toml").is_file(),
                }
            )
    return items


def load_skill_markdown(skill_file: Path, *, max_chars: int = 16000) -> tuple[dict[str, str], str]:
    """Load SKILL.md on demand with frontmatter metadata and bounded body size."""
    raw = skill_file.read_text(encoding="utf-8")
    meta = _extract_frontmatter_summary(raw)
    body = raw[:max_chars]
    return meta, body
