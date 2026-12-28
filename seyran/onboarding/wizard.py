"""Neutral local onboarding that persists settings outside the repository."""

from __future__ import annotations

import re
from pathlib import Path

from seyran.config import (
    IdentityConfig,
    MasterContext,
    WhatsAppChannelsConfig,
    save_channels,
    save_identity,
)
from seyran.hardware import apply_tuning, detect_hardware, recommend_profile

_E164_PATTERN = re.compile(r"^\+[1-9]\d{7,14}$")


def normalize_e164(raw: str) -> str:
    """Normalize and validate an E.164 phone number (empty string allowed)."""
    cleaned = re.sub(r"[\s\-()]", "", raw.strip())
    if not cleaned:
        return ""
    if not _E164_PATTERN.match(cleaned):
        raise ValueError(
            f"Número inválido '{raw}'. Usa formato internacional E.164, por ejemplo +5491112345678."
        )
    return cleaned


def run_onboarding(
    *,
    agent_name: str = "Seyran",
    language: str = "es",
    voice_id: str = "",
    master_name: str = "",
    form_of_address: str = "",
    master_role: str = "",
    master_projects: list[str] | None = None,
    master_preferences: str = "",
    master_phone: str = "",
    agent_phone: str = "",
    home: Path | None = None,
) -> tuple[Path, Path, Path]:
    """Save neutral user identity, channel allowlist, and initial hardware profile.

    All files are written outside the repository under ``SEYRAN_HOME`` (default
    ``~/.seyran``) with restrictive permissions on POSIX systems.
    """
    norm_master_phone = normalize_e164(master_phone)
    norm_agent_phone = normalize_e164(agent_phone)

    if norm_master_phone and norm_agent_phone and norm_master_phone == norm_agent_phone:
        raise ValueError("master_phone y agent_phone deben ser números distintos.")

    identity = IdentityConfig(
        agent_name=agent_name.strip() or "Seyran",
        language=language.strip() or "es",
        voice_id=voice_id.strip(),
        master=MasterContext(
            preferred_name=master_name.strip(),
            form_of_address=form_of_address.strip(),
            role=master_role.strip(),
            projects=[p.strip() for p in (master_projects or []) if p.strip()],
            preferences=master_preferences.strip(),
        ),
    )
    channels = WhatsAppChannelsConfig(
        enabled=False,
        adapter="baileys",
        master_phone=norm_master_phone,
        agent_phone=norm_agent_phone,
        strict_whitelist=True,
        report_channel_admin=False,
    )

    identity_path = save_identity(identity, home=home)
    channels_path = save_channels(channels, home=home)
    hw_report = detect_hardware(identity_path.parent)
    profile = recommend_profile(hw_report)
    runtime_path = apply_tuning(profile, home=home)
    return identity_path, channels_path, runtime_path
