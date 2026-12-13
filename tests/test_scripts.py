# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
"""Shell entrypoints must at least parse."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = [
    "scripts/check_all.sh", "scripts/deploy.sh", "scripts/release.sh",
    "scripts/run_portable.sh", "web-src/fetch-dist.sh", "install.sh", "bin/NewHuman",
]


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash not available")
@pytest.mark.parametrize("rel", SCRIPTS)
def test_script_parses(rel):
    path = ROOT / rel
    assert path.is_file(), rel
    r = subprocess.run(["bash", "-n", str(path)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
