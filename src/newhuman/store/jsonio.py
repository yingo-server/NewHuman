# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any

try:  # POSIX advisory lock; absent on some platforms
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None  # type: ignore[assignment]

_locks: dict[str, threading.RLock] = {}
_guard = threading.Lock()


def lock_for(path: str | Path) -> threading.RLock:
    key = str(path)
    with _guard:
        if key not in _locks:
            _locks[key] = threading.RLock()
        return _locks[key]


@contextmanager
def file_lock(path: str | Path):
    """Cross-process exclusive lock so two processes cannot lose writes.

    The in-process RLock only serialises threads; runner and web are separate
    processes writing the same vectors.json, which silently dropped ~60% of
    entries in testing.
    """
    if fcntl is None:
        with lock_for(path):
            yield
        return
    lock_path = Path(str(path) + ".lock")
    ensure_dir(lock_path.parent)
    fh = open(lock_path, "a+")
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        with lock_for(path):
            yield
    finally:
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        finally:
            fh.close()

def ensure_dir(path: str | Path) -> Path:
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


def read_json(path: str | Path, default: Any = None) -> Any:
    p = Path(path)
    if not p.exists():
        return default
    with lock_for(p):
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            # Never let a corrupt file be silently replaced by an empty one.
            corrupt = p.with_name(f"{p.name}.corrupt-{int(__import__('time').time())}")
            try:
                p.replace(corrupt)
            except OSError:
                pass
            logging.getLogger("newhuman.store").error(
                "corrupt_json file=%s backed_up=%s", p, corrupt.name)
            return default


def write_json(path: str | Path, data: Any) -> None:
    """Atomic write: temp file in the same directory, then os.replace."""
    p = Path(path)
    ensure_dir(p.parent)
    with lock_for(p):
        fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix=".tmp-", suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, p)
        except Exception:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise


def update_json(path: str | Path, default: Any, mutate) -> Any:
    """Read-modify-write under one lock."""
    p = Path(path)
    with file_lock(p):
        data = read_json(p, default)
        mutate(data)
        write_json(p, data)
        return data


def append_json_list(path: str | Path, key: str, item: dict, limit: int | None = None) -> None:
    def mutate(data):
        data.setdefault(key, []).append(item)
        if limit and len(data[key]) > limit:
            del data[key][: len(data[key]) - limit]

    update_json(path, {"schema": 1, key: []}, mutate)
