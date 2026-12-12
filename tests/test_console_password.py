# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
"""Writing the edit password into .env from the CLI console."""
from __future__ import annotations

import os

from newhuman.console import write_edit_password


def test_writes_new_key(tmp_path):
    env = tmp_path / ".env"
    env.write_text("NEWHUMAN_DATA_ROOT=/data\n", encoding="utf-8")
    assert write_edit_password(env, "s3cret")
    text = env.read_text(encoding="utf-8")
    assert "NEWHUMAN_DATA_ROOT=/data" in text
    assert "NEWHUMAN_EDIT_PASSWORD=s3cret" in text
    assert oct(os.stat(env).st_mode & 0o777) == "0o600"


def test_replaces_existing_key(tmp_path):
    env = tmp_path / ".env"
    env.write_text("NEWHUMAN_EDIT_PASSWORD=old\nOTHER=1\n", encoding="utf-8")
    assert write_edit_password(env, "new")
    text = env.read_text(encoding="utf-8")
    assert "NEWHUMAN_EDIT_PASSWORD=new" in text
    assert "old" not in text
    assert "OTHER=1" in text


def test_replaces_export_form(tmp_path):
    env = tmp_path / ".env"
    env.write_text("export NEWHUMAN_EDIT_PASSWORD=old\n", encoding="utf-8")
    assert write_edit_password(env, "new")
    assert "export NEWHUMAN_EDIT_PASSWORD=new" in env.read_text(encoding="utf-8")


def test_quotes_value_with_spaces(tmp_path):
    env = tmp_path / ".env"
    assert write_edit_password(env, "a b#c")
    text = env.read_text(encoding="utf-8")
    assert 'NEWHUMAN_EDIT_PASSWORD="a b#c"' in text


def test_creates_file_with_mode_600(tmp_path):
    env = tmp_path / "nested" / ".env"
    assert write_edit_password(env, "pw")
    assert env.is_file()
    assert oct(os.stat(env).st_mode & 0o777) == "0o600"
