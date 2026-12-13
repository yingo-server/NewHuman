# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
"""CLI write-command guardrails.

The edit password is read from --password / NEWHUMAN_CLI_PASSWORD only. These
tests lock that behaviour in so it cannot silently regress to a no-op.
"""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
import typer
from typer.testing import CliRunner

from newhuman.cli import _authorize_write, cli

runner = CliRunner()


def test_authorize_open_when_no_password():
    _authorize_write(SimpleNamespace(edit_password=""))  # must not raise


def test_authorize_refuses_without_secret(monkeypatch):
    monkeypatch.delenv("NEWHUMAN_CLI_PASSWORD", raising=False)
    with pytest.raises(typer.Exit) as exc:
        _authorize_write(SimpleNamespace(edit_password="pw"), "")
    assert exc.value.exit_code == 3


def test_authorize_accepts_flag_and_cli_env(monkeypatch):
    _authorize_write(SimpleNamespace(edit_password="pw"), "pw")
    monkeypatch.setenv("NEWHUMAN_CLI_PASSWORD", "pw")
    _authorize_write(SimpleNamespace(edit_password="pw"))
    with pytest.raises(typer.Exit):
        _authorize_write(SimpleNamespace(edit_password="pw"), "wrong")


def test_cli_env_password_is_not_used_as_secret(monkeypatch):
    """NEWHUMAN_EDIT_PASSWORD in the environment must not auto-authorize."""
    monkeypatch.setenv("NEWHUMAN_EDIT_PASSWORD", "pw")
    monkeypatch.delenv("NEWHUMAN_CLI_PASSWORD", raising=False)
    with pytest.raises(typer.Exit) as exc:
        _authorize_write(SimpleNamespace(edit_password="pw"), "")
    assert exc.value.exit_code == 3


def test_set_requires_password(data_root, monkeypatch):
    monkeypatch.delenv("NEWHUMAN_CLI_PASSWORD", raising=False)
    r = runner.invoke(cli, ["set", "debounce_seconds=5"])
    assert r.exit_code == 3


def test_set_with_password_writes(data_root, monkeypatch):
    monkeypatch.delenv("NEWHUMAN_CLI_PASSWORD", raising=False)
    r = runner.invoke(cli, ["set", "debounce_seconds=5", "--password", "pw"])
    assert r.exit_code == 0, r.output
    overrides = data_root / "overrides.json"
    assert overrides.is_file()
    assert float(json.loads(overrides.read_text(encoding="utf-8"))["debounce_seconds"]) == 5.0


def test_profile_save_refuses_empty(data_root, monkeypatch):
    monkeypatch.delenv("NEWHUMAN_CLI_PASSWORD", raising=False)
    r = runner.invoke(cli, ["profile", "save", "p1", "--password", "pw"])
    assert r.exit_code == 2
