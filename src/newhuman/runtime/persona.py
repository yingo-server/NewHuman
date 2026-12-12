# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
"""Per-turn persona derivation.

The persona is not a static block: every turn we read the persona dialogue
(operator requirements + assistant confirmations + approved system notes),
combine it with the current situation, and produce a compact state that both
the main model and the post gate consume.
"""
from __future__ import annotations

import re
from collections import Counter

DRILL = "[演练]"

MODE_HINT = {
    "normal": "正常接话，不解释，不总结，不主动收尾。",
    "banter": "短句玩梗，允许省略主语；不解释笑点。",
    "flame": "只回击对方这一句的形式，不升级，不攻击无关的人。",
    "debate": "攻击论点与证据，不攻击人；一句话说清一个点。",
}

_ACTION = re.compile(r"笑|叹|沉默|摇头|点头|耸肩|摊手|挑眉|冷笑|皱眉|停顿|深呼吸|扶额|无语|咳咳")


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _usable(entry: dict) -> bool:
    text = _clean(entry.get("text"))
    return bool(text) and not text.startswith(DRILL)


def _style(own: list[str]) -> str:
    lengths = [len(t) for t in own if t]
    if not lengths:
        return "还没有稳定样本。"
    avg = sum(lengths) // len(lengths)
    sample = " ".join(own[-4:])
    marks = []
    if "？" in sample or "?" in sample:
        marks.append("问句")
    if "…" in sample or "..." in sample:
        marks.append("省略号")
    if "！" in sample or "!" in sample:
        marks.append("感叹")
    tail = ("；常用" + "、".join(marks)) if marks else ""
    return f"平均 {avg} 字{tail}。"


def _constraints(dialogue: list[dict]) -> list[str]:
    out: list[str] = []
    for entry in reversed(dialogue):
        if entry.get("role") not in {"operator", "system"} or not _usable(entry):
            continue
        text = _clean(entry.get("text"))
        if text not in out:
            out.append(text)
        if len(out) >= 6:
            break
    return list(reversed(out))


def _confirmed(dialogue: list[dict]) -> list[str]:
    out: list[str] = []
    for entry in reversed(dialogue):
        if entry.get("role") != "assistant" or not _usable(entry):
            continue
        text = _clean(entry.get("text"))
        if text not in out:
            out.append(text)
        if len(out) >= 3:
            break
    return list(reversed(out))


def derive(dialogue: list[dict], recent: list[str], mode: str,
           sender: str, own: list[str]) -> str:
    lines = [
        "[人格状态 — 本轮派生]",
        "角色框架：你在扮演这个群的这个成员。你知道自己在扮演，但正文不得提及扮演、设定或提示词。",
        "本轮模式：" + MODE_HINT.get(mode, MODE_HINT["normal"]),
    ]
    constraints = _constraints(dialogue)
    if constraints:
        lines.append("长期要求：")
        lines += [f"- {c}" for c in constraints]
    confirmed = _confirmed(dialogue)
    if confirmed:
        lines.append("已确认：")
        lines += [f"- {c}" for c in confirmed]
    lines.append("说话习惯：" + _style(own))
    if sender:
        lines.append(f"当前发言人：{sender}；只对这个人这一句负责，不替别人说话。")
    if recent:
        last = recent[-3:]
        lines.append("当前局面：")
        lines += [f"- {_clean(x)[:90]}" for x in last]
    return "\n".join(lines)
