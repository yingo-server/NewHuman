# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
"""JSON corruption must not destroy data."""
from __future__ import annotations

import json

import pytest

from newhuman.store.jsonio import CorruptJSON, read_json, update_json


def test_read_json_keeps_corrupt_original(tmp_path):
    p = tmp_path / "x.json"
    p.write_text("{not valid", encoding="utf-8")
    assert read_json(p, {"ok": True}) == {"ok": True}
    assert p.exists()                     # original preserved
    assert list(tmp_path.glob("x.json.corrupt-*"))  # backup made


def test_update_json_refuses_to_overwrite_corrupt(tmp_path):
    p = tmp_path / "x.json"
    p.write_text("{not valid", encoding="utf-8")
    with pytest.raises(CorruptJSON):
        update_json(p, {"schema": 1}, lambda d: d.update(a=1))
    assert p.read_text(encoding="utf-8") == "{not valid"


def test_update_json_works_on_missing_file(tmp_path):
    p = tmp_path / "x.json"
    update_json(p, {"schema": 1, "items": []}, lambda d: d["items"].append(1))
    assert json.loads(p.read_text(encoding="utf-8"))["items"] == [1]
