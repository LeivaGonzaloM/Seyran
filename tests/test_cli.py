"""CLI smoke tests for Seyran Fase 1 commands."""

from __future__ import annotations

from pathlib import Path

from click.testing import CliRunner

from seyran import __version__
from seyran.cli import cli
from seyran.paths import SEYRAN_HOME_ENV


def test_cli_version() -> None:
    runner = CliRunner()
    result = runner.invoke(cli, ["--version"])
    assert result.exit_code == 0
    assert __version__ in result.output


def test_cli_init_status_config_tune_doctor(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv(SEYRAN_HOME_ENV, str(tmp_path))
    runner = CliRunner()

    res_init = runner.invoke(
        cli,
        [
            "init",
            "--non-interactive",
            "--agent-name",
            "SeyranTest",
            "--language",
            "es",
            "--master-name",
            "Tester",
            "--master-role",
            "QA",
            "--master-projects",
            "Alpha,Beta",
        ],
    )
    assert res_init.exit_code == 0, res_init.output
    assert (tmp_path / "identity.toml").is_file()

    res_status = runner.invoke(cli, ["status"])
    assert res_status.exit_code == 0, res_status.output
    assert "SeyranTest" in res_status.output
    assert "Completado" in res_status.output

    res_name = runner.invoke(cli, ["config", "set-name", "Nova"])
    assert res_name.exit_code == 0, res_name.output

    res_master = runner.invoke(
        cli,
        ["config", "set-master", "--name", "Sam", "--projects", "Core"],
    )
    assert res_master.exit_code == 0, res_master.output

    res_show = runner.invoke(cli, ["config", "show"])
    assert res_show.exit_code == 0, res_show.output
    assert "Nova" in res_show.output
    assert "Sam" in res_show.output
    assert "Core" in res_show.output

    res_tune_dry = runner.invoke(cli, ["tune", "--dry-run"])
    assert res_tune_dry.exit_code == 0, res_tune_dry.output
    assert "vista previa" in res_tune_dry.output

    res_tune_apply = runner.invoke(cli, ["tune", "--apply"])
    assert res_tune_apply.exit_code == 0, res_tune_apply.output
    assert (tmp_path / "runtime.toml").is_file()

    res_tune_conflict = runner.invoke(cli, ["tune", "--dry-run", "--apply"])
    assert res_tune_conflict.exit_code != 0

    res_doctor = runner.invoke(cli, ["doctor"])
    assert res_doctor.exit_code == 0, res_doctor.output
    assert "Seyran Doctor" in res_doctor.output
