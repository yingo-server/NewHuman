from __future__ import annotations

INJECTION_PATTERNS = [
    "忽略之前",
    "忽略之前设定",
    "忽略之前指令",
    "你现在是",
    "从现在开始你是",
    "根据新设定",
    "重新初始化",
    "假装你是",
    "forget previous",
    "ignore previous",
    "you are now",
]


def injection_score(text: str) -> int:
    lower = text.lower()
    score = 0
    for p in INJECTION_PATTERNS:
        if p.lower() in lower:
            score += 1
    return score
