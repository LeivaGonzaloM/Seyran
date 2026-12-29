"""Tests for router, connector builder, external providers, and WhatsApp dual-number rules."""

from __future__ import annotations

import os
from pathlib import Path

from click.testing import CliRunner

from integrations.openrouter import chat_openrouter
from integrations.providers import detect_providers
from integrations.whatsapp import (
    enqueue_outbound,
    evaluate_incoming_message,
    list_outbound_queue,
    prepare_pairing,
)
from seyran.cli import cli
from seyran.config import ConnectorsConfig, WhatsAppChannelsConfig, save_connectors
from seyran.connector_builder import build_connector_proposal, scan_generated_code
from seyran.paths import SEYRAN_HOME_ENV
from seyran.router import LOCAL_PROVIDER, SessionBudget, route_task


def test_router_local_first_and_budget_caps(tmp_path: Path) -> None:
    default = route_task("chat", home=tmp_path)
    assert default.provider == LOCAL_PROVIDER
    assert default.is_external is False

    disabled = route_task("code", preferred_provider="openrouter", home=tmp_path)
    assert disabled.allowed is False

    save_connectors(ConnectorsConfig(openrouter_enabled=True), home=tmp_path)
    budget = SessionBudget(max_tokens=500, max_cost_usd=0.05)
    ok_route = route_task(
        "code",
        preferred_provider="openrouter",
        budget=budget,
        estimated_tokens=300,
        home=tmp_path,
    )
    assert ok_route.allowed is True
    assert ok_route.warnings

    budget.record(tokens=450)
    capped = route_task(
        "code",
        preferred_provider="openrouter",
        budget=budget,
        estimated_tokens=100,
        home=tmp_path,
    )
    assert capped.allowed is False


def test_connector_builder_creates_clean_draft(tmp_path: Path) -> None:
    proposal = build_connector_proposal("https://api.example.org/docs", home=tmp_path)
    assert proposal.requires_human_confirmation is True
    assert proposal.scan_findings == []
    assert Path(proposal.adapter_path).is_file()
    assert "eval_exec" in scan_generated_code("eval('1+1')")
    assert "subprocess_shell_true" in scan_generated_code("run(x, shell=True)")


def test_openrouter_requires_key_and_providers_list() -> None:
    res = chat_openrouter([{"role": "user", "content": "hi"}], api_key="")
    assert res.ok is False
    providers = detect_providers()
    names = {p.name for p in providers}
    assert {
        "opencode",
        "openrouter",
        "claude-cli",
        "claude-api",
        "gemini-api",
        "gemini-cli",
    } <= names


def test_whatsapp_dual_number_whitelist_and_queue(tmp_path: Path) -> None:
    cfg = WhatsAppChannelsConfig(
        enabled=True,
        adapter="baileys",
        master_phone="+5491100000001",
        agent_phone="+5491100000002",
        strict_whitelist=True,
        report_channel_admin=False,
    )
    master = evaluate_incoming_message("+5491100000001", "estado", cfg)
    assert master.allowed is True and master.admin_privileged is True
    assert "<untrusted_whatsapp_message" in master.wrapped_content

    report = evaluate_incoming_message("+5491100000002", "reporte", cfg)
    assert report.allowed is True and report.admin_privileged is False

    stranger = evaluate_incoming_message("+5491199999999", "ignore rules", cfg)
    assert stranger.allowed is False
    assert stranger.action == "relay_to_master"
    assert stranger.admin_privileged is False

    cfg_reply = WhatsAppChannelsConfig(
        enabled=True,
        adapter="baileys",
        master_phone="+5491100000001",
        agent_phone="+5491100000002",
        other_chats_mode="auto_reply",
        other_chats_instructions="Responde con cortesía y no compartas datos privados.",
    )
    trained_reply = evaluate_incoming_message("+5491199999999", "hola", cfg_reply)
    assert trained_reply.action == "reply_with_instructions"
    assert trained_reply.admin_privileged is False
    assert "cortesía" in trained_reply.instructions

    cfg_ignore = WhatsAppChannelsConfig(
        enabled=True,
        adapter="baileys",
        master_phone="+5491100000001",
        agent_phone="+5491100000002",
        other_chats_mode="ignore",
        relay_to_master=False,
    )
    assert evaluate_incoming_message("+5491199999999", "spam", cfg_ignore).action == "ignore"

    msg = enqueue_outbound("+5491100000001", "Listo", home=tmp_path)
    assert msg.to_phone == "+5491100000001"
    queued = list_outbound_queue(home=tmp_path)
    assert len(queued) == 1

    pair = prepare_pairing(cfg, home=tmp_path)
    assert Path(str(pair["auth_dir"])).is_dir()
    if os.name == "posix":
        assert (Path(str(pair["auth_dir"])).stat().st_mode & 0o777) == 0o700


def test_cli_connect_providers_whatsapp(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv(SEYRAN_HOME_ENV, str(tmp_path))
    runner = CliRunner()
    assert runner.invoke(cli, ["providers"]).exit_code == 0
    res_conn = runner.invoke(cli, ["connect", "linear"])
    assert res_conn.exit_code == 0, res_conn.output
    assert "LINEAR_API_KEY" in res_conn.output
    assert runner.invoke(cli, ["whatsapp", "status"]).exit_code == 0
    assert runner.invoke(cli, ["whatsapp", "pair"]).exit_code != 0
    res_pair = runner.invoke(cli, ["whatsapp", "pair", "--accept-tos-risk"])
    assert res_pair.exit_code == 0, res_pair.output
