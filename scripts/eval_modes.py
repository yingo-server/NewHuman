#!/usr/bin/env python3
"""Deterministic mode/fast-path evaluation fixture.

Runs without network and with a tiny, reviewable corpus. CI treats a mismatch
as a release blocker, so changing the detector requires updating the fixture.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from newhuman.runtime.modes import detect, fast_modes  # noqa: E402

CASES = [
    ("你他妈闭嘴", "flame"),
    ("滚吧，别在这装", "flame"),
    ("为什么这个方案更好，拿出证据", "debate"),
    ("你这个论证有问题", "debate"),
    ("哈哈这也太搞笑了", "banter"),
    ("今天吃什么", "normal"),
    ("这个滚动条有点卡", "normal"),
    ("这个滚动条为什么不顺滑", "normal"),
]

class S:
    fast_path_enabled = True
    fast_path_modes = "flame,debate"

def main() -> int:
    failed = []
    for text, expected in CASES:
        got = detect(text)
        if got != expected:
            failed.append({"text": text, "expected": expected, "got": got})
    modes = fast_modes(S())
    if modes != {"flame", "debate"}:
        failed.append({"fast_modes": sorted(modes)})
    print(json.dumps({"cases": len(CASES), "failed": failed}, ensure_ascii=False, indent=2))
    return 1 if failed else 0

if __name__ == "__main__":
    raise SystemExit(main())
