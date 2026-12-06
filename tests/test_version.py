from __future__ import annotations

import re
from pathlib import Path

from newhuman.version import __version__


def test_pyproject_version_matches():
    root = Path(__file__).resolve().parents[1]
    text = (root / "pyproject.toml").read_text(encoding="utf-8")
    match = re.search(r'^version\s*=\s*"([^"]+)"', text, re.M)
    assert match, "version missing in pyproject.toml"
    assert match.group(1) == __version__


def test_web_package_version_matches():
    import json

    root = Path(__file__).resolve().parents[1]
    data = json.loads((root / "web-src" / "package.json").read_text(encoding="utf-8"))
    assert data["version"] == __version__


def test_changelog_mentions_version():
    root = Path(__file__).resolve().parents[1]
    text = (root / "CHANGELOG.md").read_text(encoding="utf-8")
    assert f"## v{__version__}" in text
