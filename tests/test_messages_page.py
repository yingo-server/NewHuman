# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
"""Pagination and search over the message history."""
from __future__ import annotations

from newhuman.settings import Settings
from newhuman.store.repo import Repo, update_json


def _seed(repo: Repo, gid: str, n: int) -> None:
    repo.ensure_group(gid)
    records = [
        {"dir": "in", "sender_id": f"u{i % 2}", "sender_name": f"用户{i % 2}",
         "raw_text": f"message {i} alpha" if i % 2 else f"消息 {i} beta"}
        for i in range(n)
    ]
    update_json(repo.message_path(gid), {"schema": 1, "records": []},
                lambda data: data.update(records=records))


def test_messages_page_returns_newest_first(data_root):
    repo = Repo(data_root, "default")
    _seed(repo, "g", 10)
    page = repo.messages_page("g", offset=0, limit=3)
    assert page["total"] == 10
    assert len(page["records"]) == 3
    # newest-first slice holds records 7,8,9 (inside one page, chronological)
    texts = [r["raw_text"] for r in page["records"]]
    assert any("9" in t for t in texts)
    assert not any(" 0 " in t or t.endswith(" 0") for t in texts)


def test_messages_page_offset(data_root):
    repo = Repo(data_root, "default")
    _seed(repo, "g", 10)
    p0 = repo.messages_page("g", offset=0, limit=4)
    p1 = repo.messages_page("g", offset=4, limit=4)
    p2 = repo.messages_page("g", offset=8, limit=4)
    assert [r["raw_text"] for r in p0["records"]] != [r["raw_text"] for r in p1["records"]]
    assert len(p2["records"]) == 2  # only 2 left after 8
    assert p2["total"] == 10


def test_messages_page_search_text(data_root):
    repo = Repo(data_root, "default")
    _seed(repo, "g", 10)
    page = repo.messages_page("g", query="alpha")
    assert page["total"] == 5  # odd indices 1,3,5,7,9
    assert all("alpha" in r["raw_text"] for r in page["records"])


def test_messages_page_search_sender(data_root):
    repo = Repo(data_root, "default")
    _seed(repo, "g", 10)
    page = repo.messages_page("g", query="用户1")
    assert page["total"] == 5
    assert page["records"]


def test_messages_page_search_no_match(data_root):
    repo = Repo(data_root, "default")
    _seed(repo, "g", 10)
    page = repo.messages_page("g", query="zzzz-not-here")
    assert page["total"] == 0
    assert page["records"] == []
