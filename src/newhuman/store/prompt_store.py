# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
from __future__ import annotations

from pathlib import Path


class PromptStore:
    """Static, user-editable prompts stored as plain text files."""

    DEFAULT_POST = "post.txt"

    def __init__(self, root: str = "data/prompts"):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        legacy = self.root / "post_system.txt"
        current = self.root / "post.txt"
        if legacy.is_file() and not current.exists():
            try:
                current.write_text(legacy.read_text(encoding="utf-8"), encoding="utf-8")
            except OSError:
                pass

    def path(self, name: str) -> Path:
        safe = "".join(c for c in name if c.isalnum() or c in "-_.") or "prompt.txt"
        return self.root / safe

    def get(self, name: str, default: str) -> str:
        p = self.path(name)
        if p.exists():
            try:
                text = p.read_text(encoding="utf-8").strip()
                if text:
                    return text
            except Exception:
                pass
        return default

    def set(self, name: str, text: str) -> None:
        p = self.path(name)
        p.write_text(text.strip() + "\n", encoding="utf-8")

    def reset(self, name: str) -> None:
        p = self.path(name)
        if p.exists():
            p.unlink()
