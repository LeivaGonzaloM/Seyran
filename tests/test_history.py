"""Tests for local JSONL chat history store."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from seyran.history import (
    append_message,
    clear_session,
    list_sessions,
    load_messages,
    validate_session_id,
)


def test_history_round_trip_and_permissions(tmp_path: Path) -> None:
    append_message("work_1", "user", "Hola", home=tmp_path)
    append_message("work_1", "assistant", "Hola, en qué ayudo?", model="test-model", home=tmp_path)

    sessions = list_sessions(home=tmp_path)
    assert sessions == ["work_1"]

    msgs = load_messages("work_1", home=tmp_path)
    assert len(msgs) == 2
    assert msgs[0].role == "user"
    assert msgs[1].model == "test-model"

    hist_file = tmp_path / "history" / "work_1.jsonl"
    if os.name == "posix":
        assert (hist_file.stat().st_mode & 0o777) == 0o600

    assert clear_session("work_1", home=tmp_path) is True
    assert load_messages("work_1", home=tmp_path) == []


def test_history_rejects_path_traversal() -> None:
    for bad in ("../secret", "a/b", "foo.bar", "x" * 65):
        with pytest.raises(ValueError):
            validate_session_id(bad)
