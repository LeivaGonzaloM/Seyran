"""Tests for skills profiles, lockfile verification, and progressive disclosure."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from click.testing import CliRunner

from seyran.cli import cli
from seyran.paths import SEYRAN_HOME_ENV
from seyran.skills import (
    build_progressive_index,
    disable_profile,
    enable_profile,
    get_profile_venv_path,
    load_lockfile,
    load_skill_markdown,
    verify_file_sha256,
)


def test_only_core_active_by_default(tmp_path: Path) -> None:
    idx, count = build_progressive_index(home=tmp_path)
    assert count == 1
    assert "diagram-design" in idx
    assert "anthropic-cybersecurity-skills" not in idx
    assert "scientific-agent-skills" not in idx


def test_security_profile_requires_explicit_confirmation(tmp_path: Path) -> None:
    with pytest.raises(PermissionError, match="defensivo autorizado"):
        enable_profile("security", home=tmp_path)

    state = enable_profile("security", confirm_authorized_defensive=True, home=tmp_path)
    assert "security" in state.active_profiles
    assert state.security_authorization_confirmed is True

    idx, count = build_progressive_index(home=tmp_path)
    assert count == 2
    assert "anthropic-cybersecurity-skills" in idx

    state = disable_profile("security", home=tmp_path)
    assert "security" not in state.active_profiles
    assert state.security_authorization_confirmed is False


def test_lockfile_sha256_and_progressive_markdown(tmp_path: Path) -> None:
    entries = load_lockfile()
    assert len(entries) >= 3
    venv_path = get_profile_venv_path("science", home=tmp_path)
    assert "venvs/science" in str(venv_path).replace("\\", "/")

    sample = tmp_path / "SKILL.md"
    sample.write_text("---\nname: demo\ndescription: Test skill\n---\n# Body\nOK", encoding="utf-8")
    digest = hashlib.sha256(sample.read_bytes()).hexdigest()
    assert verify_file_sha256(sample, digest) is True
    assert verify_file_sha256(sample, "0" * 64) is False

    meta, body = load_skill_markdown(sample)
    assert meta["name"] == "demo"
    assert "# Body" in body


def test_cli_skills_commands(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv(SEYRAN_HOME_ENV, str(tmp_path))
    runner = CliRunner()
    assert runner.invoke(cli, ["skills", "list"]).exit_code == 0
    assert runner.invoke(cli, ["skills", "enable", "security"]).exit_code != 0
    res_ok = runner.invoke(cli, ["skills", "enable", "security", "--confirm-authorized-defensive"])
    assert res_ok.exit_code == 0, res_ok.output
    res_idx = runner.invoke(cli, ["skills", "index"])
    assert res_idx.exit_code == 0
    assert "anthropic-cybersecurity-skills" in res_idx.output
