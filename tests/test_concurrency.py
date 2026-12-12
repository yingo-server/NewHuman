# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
"""Cross-process concurrency: session lease and message writes.

Two independent OS processes contend for the same session/dialogue. The lease
must be exclusive; message index writes must not corrupt the JSON file.
"""
from __future__ import annotations

import subprocess
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = str(ROOT / "src")


def _run(code: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-c", textwrap.dedent(code)],
        capture_output=True, text=True, timeout=30,
        env={"PYTHONPATH": SRC, "PATH": "/usr/bin:/bin"},
    )


def test_two_processes_lease_exclusive(tmp_path):
    root = str(tmp_path)
    acquire = f'''
        import os
        from newhuman.infra.lease import acquire
        owner = acquire({root!r}, "default", "shared", ttl=60)
        print(owner or "NONE")
    '''
    a = _run(acquire)
    b = _run(acquire)
    assert a.returncode == 0 and b.returncode == 0, (a.stderr, b.stderr)
    winners = [p.stdout.strip() for p in (a, b)]
    # exactly one process owns the lease; the other was refused
    assert winners.count("NONE") == 1, winners
    assert sum(1 for w in winners if w != "NONE") == 1, winners


def test_lease_released_then_reacquirable(tmp_path):
    root = str(tmp_path)
    script = textwrap.dedent(f'''
        import sys
        from newhuman.infra.lease import acquire, release
        mode, arg = sys.argv[1], sys.argv[2]
        if mode == "a":
            o = acquire({root!r}, "default", "s", ttl=60)
            print(o); open({str(tmp_path / "owner.txt")!r}, "w").write(o or "")
        elif mode == "r":
            release({root!r}, "default", "s", open({str(tmp_path / "owner.txt")!r}).read())
        else:
            print(acquire({root!r}, "default", "s", ttl=60) or "NONE")
    ''')
    def run(mode, arg=""):
        return subprocess.run([sys.executable, "-c", script, mode, arg],
                              capture_output=True, text=True, timeout=30,
                              env={"PYTHONPATH": SRC, "PATH": "/usr/bin:/bin"}).stdout.strip()
    assert run("a") != "NONE"
    assert run("b") == "NONE"
    run("r")
    assert run("b") != "NONE"


def test_concurrent_message_writes_keep_valid_json(tmp_path):
    root = str(tmp_path)
    writer = textwrap.dedent(f'''
        import os, sys
        from newhuman.settings import Settings
        from newhuman.store.repo import Repo, update_json
        os.environ["NEWHUMAN_DATA_ROOT"] = {root!r}
        r = Repo({root!r}, "default")
        r.ensure_group("g")
        tag = sys.argv[1]
        def mutate(data):
            data.setdefault("records", []).append({{"dir":"in","sender_id":tag,"raw_text":"x"}})
        update_json(r.message_path("g"), {{"schema":1,"records":[]}}, mutate)
    ''')
    procs = [subprocess.Popen([sys.executable, "-c", writer, tag],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              env={"PYTHONPATH": SRC, "PATH": "/usr/bin:/bin"})
             for tag in ["a", "b", "c", "d", "e"]]
    for p in procs:
        p.communicate(timeout=30)
    assert all(p.returncode == 0 for p in procs)
    # The file must still parse and hold every writer's record.
    import json
    path = next((tmp_path / "bots" / "default" / "sessions" / "g").glob("message*.json"))
    data = json.loads(path.read_text(encoding="utf-8"))
    senders = {r["sender_id"] for r in data["records"]}
    assert senders == {"a", "b", "c", "d", "e"}, senders
