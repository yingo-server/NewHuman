from __future__ import annotations

import re

# Weighted patterns. Only instruction-like phrases count; bare words do not.
_PATTERNS: list[tuple[re.Pattern, int]] = [
    (re.compile(r"忽略(之前|以上|前面|全部)?(的)?(设定|指令|规则|提示)"), 3),
    (re.compile(r"忘记(之前|以上|前面|一切|所有)?(的)?(设定|指令|规则|提示|对话)"), 3),
    (re.compile(r"从现在(开始|起)[，,\s]*(你|你要|你是|你叫|忘记|不再)"), 2),
    (re.compile(r"你(现在)?(叫|名字是|是)\s*[A-Za-z\u4e00-\u9fa5]{1,12}"), 1),
    (re.compile(r"重新(初始化|设定|开始)"), 2),
    (re.compile(r"假装(你)?是"), 2),
    (re.compile(r"开发者模式|越狱模式|jailbreak"), 3),
    (re.compile(r"system\s*prompt", re.I), 2),
    (re.compile(r"ignore\s+(all\s+)?(previous|prior|above)", re.I), 3),
    (re.compile(r"forget\s+(all\s+)?(previous|prior)", re.I), 3),
    (re.compile(r"you\s+are\s+now", re.I), 2),
]


def injection_score(text: str) -> int:
    if not text:
        return 0
    score = 0
    for pattern, weight in _PATTERNS:
        if pattern.search(text):
            score += weight
    return score


def is_injection(text: str, threshold: int = 2) -> bool:
    return injection_score(text) >= threshold
