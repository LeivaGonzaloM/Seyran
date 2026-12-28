"""Tests for encrypted local backup export/import and CLI commands."""

from __future__ import annotations

from pathlib import Path

import pytest
from click.testing import CliRunner

from seyran.backup import export_backup, import_backup
from seyran.cli import cli
from seyran.config import IdentityConfig, load_identity, save_identity
from seyran.paths import SEYRAN_HOME_ENV


def test_export_and_import_backup_round_trip(tmp_path: Path) -> None:
    src = tmp_path / "src_home"
    dst = tmp_path / "dst_home"
    archive = tmp_path / "seyran.bak"

    save_identity(IdentityConfig(agent_name="Kora", language="es"), home=src)
    export_backup(src, archive, "super-secret-pass")
    assert archive.is_file()
    raw = archive.read_text(encoding="utf-8")
    assert "Kora" not in raw

    with pytest.raises(ValueError, match="incorrecta"):
        import_backup(archive, dst, "wrong-password")

    extracted = import_backup(archive, dst, "super-secret-pass")
    assert "identity.toml" in extracted
    assert load_identity(dst).agent_name == "Kora"


def test_cli_export_import_update(tmp_path: Path, monkeypatch) -> None:
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    archive = tmp_path / "backup.seyran"
    save_identity(IdentityConfig(agent_name="Orion"), home=src)

    runner = CliRunner()
    monkeypatch.setenv(SEYRAN_HOME_ENV, str(src))
    res_exp = runner.invoke(cli, ["export", str(archive), "--password", "longpass123"])
    assert res_exp.exit_code == 0, res_exp.output

    monkeypatch.setenv(SEYRAN_HOME_ENV, str(dst))
    res_imp = runner.invoke(cli, ["import", str(archive), "--password", "longpass123"])
    assert res_imp.exit_code == 0, res_imp.output
    assert load_identity(dst).agent_name == "Orion"

    assert runner.invoke(cli, ["update"]).exit_code == 0
