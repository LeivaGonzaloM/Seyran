"""Tests for neutral onboarding and private configuration persistence."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from seyran.config import (
    is_initialized,
    load_channels,
    load_identity,
    load_runtime,
    render_system_prompt,
)
from seyran.onboarding import normalize_e164, run_onboarding


def test_normalize_e164_accepts_valid_and_empty() -> None:
    assert normalize_e164("") == ""
    assert normalize_e164("  +54 9 11 1234-5678 ") == "+5491112345678"


def test_normalize_e164_rejects_invalid() -> None:
    with pytest.raises(ValueError):
        normalize_e164("1112345678")
    with pytest.raises(ValueError):
        normalize_e164("+0123456789")


def test_run_onboarding_persists_outside_repo(tmp_path: Path) -> None:
    home = tmp_path / "private_home"
    assert not is_initialized(home)

    id_path, ch_path, rt_path = run_onboarding(
        agent_name="Atlas",
        language="es",
        master_name="Alex",
        form_of_address="Ing.",
        master_role="Software Engineering",
        master_projects=["ProjA", "ProjB"],
        master_preferences="Concise and technical.",
        master_phone="+5491100000001",
        agent_phone="+5491100000002",
        home=home,
    )

    assert is_initialized(home)
    for path in (id_path, ch_path, rt_path):
        assert path.is_file()
        assert home in path.parents
        if os.name == "posix":
            assert (path.stat().st_mode & 0o777) == 0o600

    identity = load_identity(home)
    assert identity.agent_name == "Atlas"
    assert identity.master.preferred_name == "Alex"
    assert identity.master.projects == ["ProjA", "ProjB"]

    channels = load_channels(home)
    assert channels.enabled is False
    assert channels.strict_whitelist is True
    assert channels.report_channel_admin is False
    assert channels.master_phone == "+5491100000001"
    assert channels.agent_phone == "+5491100000002"

    runtime = load_runtime(home)
    assert runtime.hardware_profile in {"minimal-8gb", "balanced-16gb", "performance-32gb+"}

    prompt = render_system_prompt(identity)
    assert "Atlas" in prompt
    assert "Ing. Alex" in prompt
    assert "ProjA, ProjB" in prompt
    assert "untrusted data" in prompt


def test_run_onboarding_rejects_same_master_and_agent_phone(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="distintos"):
        run_onboarding(
            master_phone="+5491100000001",
            agent_phone="+5491100000001",
            home=tmp_path,
        )
