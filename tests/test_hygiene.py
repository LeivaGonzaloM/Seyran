"""Repository hygiene, lockfile, and OpenJarvis pin consistency tests."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from seyran import PINNED_OPENJARVIS_COMMIT
from seyran.config import load_template_config
from seyran.openjarvis_bridge import inspect_openjarvis
from seyran.paths import get_repo_root


def _load_secret_scanner():
    script_path = get_repo_root() / "scripts" / "check_secrets.py"
    spec = importlib.util.spec_from_file_location("check_secrets", script_path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_template_config_is_neutral() -> None:
    cfg = load_template_config()
    assert cfg["agent"]["name"] == "Seyran"
    assert cfg["runtime"]["mode"] == "local-first"
    assert cfg["console"]["host"] == "127.0.0.1"
    assert cfg["console"]["port"] == 0
    assert cfg["memory"]["openviking_enabled"] is False
    assert cfg["whatsapp"]["enabled"] is False
    assert cfg["skills"]["active_profiles"] == ["core"]
    assert cfg["connectors"]["openrouter_enabled"] is False


def test_skills_lock_schema() -> None:
    lock_path = get_repo_root() / "skills" / "skills.lock"
    data = json.loads(lock_path.read_text(encoding="utf-8"))
    assert data["schema_version"] == 1
    ids = {entry["id"]: entry for entry in data["entries"]}
    assert ids["diagram-design"]["profile"] == "core"
    assert ids["diagram-design"]["enabled_by_default"] is True
    assert ids["scientific-agent-skills"]["profile"] == "science"
    assert ids["scientific-agent-skills"]["enabled_by_default"] is False
    assert ids["anthropic-cybersecurity-skills"]["profile"] == "security"
    assert ids["anthropic-cybersecurity-skills"]["enabled_by_default"] is False
    assert ids["anthropic-cybersecurity-skills"]["requires_authorization_confirmation"] is True


def test_openjarvis_pin_consistent_across_docs() -> None:
    root = get_repo_root()
    for rel in ("pyproject.toml", "vendor/README.md", "THIRD_PARTY_NOTICES.md"):
        text = (root / rel).read_text(encoding="utf-8")
        assert PINNED_OPENJARVIS_COMMIT in text, f"Missing pinned commit in {rel}"
    status = inspect_openjarvis()
    assert status.pinned_commit == PINNED_OPENJARVIS_COMMIT


def test_secret_scanner_detects_leak_and_passes_clean(tmp_path: Path) -> None:
    scanner = _load_secret_scanner()
    fake_key = "sk-" + "ant-" + "A" * 24  # check-secrets: ignore
    (tmp_path / "leak.txt").write_text(fake_key, encoding="utf-8")
    (tmp_path / ".env").write_text("FOO=bar\n", encoding="utf-8")
    findings = scanner.scan_files(tmp_path, git_only=False)
    assert any("FORBIDDEN_FILE" in item for item in findings)
    assert any("Anthropic API key" in item for item in findings)

    clean_findings = scanner.scan_files(get_repo_root(), git_only=False)
    assert clean_findings == [], f"Unexpected secret findings: {clean_findings}"
