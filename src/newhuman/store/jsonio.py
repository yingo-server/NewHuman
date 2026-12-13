# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
from __future__ import annotations

import json
import logging
import os
import shutil
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

try:  # POSIX advisory lock; absent on some platforms
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None  # type: ignore[assignment]

_locks: dict[str, threading.RLock] = {}
_guard = threading.Lock()

class CorruptJSON(RuntimeError):
    """Raised by update_json when the file exists but cannot be parsed.

    Refusing to overwrite keeps the damaged data on disk for recovery instead
    of silently replacing it with an empty structure.
    """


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


def _backup_corrupt(p: Path) -> Path | None:
    """Copy a corrupt file to a unique sibling, leaving the original intact."""
    corrupt = p.with_name(f"{p.name}.corrupt-{int(time.time())}-{os.getpid()}")
    try:
        shutil.copy2(p, corrupt)
        return corrupt
    except OSError:
        return None


def read_json(path: str | Path, default: Any = None) -> Any:
    p = Path(path)
    if not p.exists():
        return default
    with lock_for(p):
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            # Do not move or clear the file: keep it for recovery and return the
            # default only for this read.
            corrupt = _backup_corrupt(p)
            logging.getLogger("newhuman.store").error(
                "corrupt_json file=%s backed_up=%s",
                p, corrupt.name if corrupt else "(failed)")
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


def _read_for_update(p: Path, default: Any) -> Any:
    """Read for a read-modify-write. Raises if an existing file is corrupt."""
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        corrupt = _backup_corrupt(p)
        logging.getLogger("newhuman.store").error(
            "corrupt_json_on_write file=%s backed_up=%s",
            p, corrupt.name if corrupt else "(failed)")
        raise CorruptJSON(f"{p} is corrupt; refusing to overwrite") from exc


def update_json(path: str | Path, default: Any, mutate) -> Any:
    """Read-modify-write under one lock. Never overwrites a corrupt file."""
    p = Path(path)
    with file_lock(p):
        data = _read_for_update(p, default)
        mutate(data)
        write_json(p, data)
        return data


def append_json_list(path: str | Path, key: str, item: dict, limit: int | None = None) -> None:
    def mutate(data):
        data.setdefault(key, []).append(item)
        if limit and len(data[key]) > limit:
            del data[key][: len(data[key]) - limit]

    update_json(path, {"schema": 1, key: []}, mutate)
