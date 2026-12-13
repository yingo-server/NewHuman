# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
"""Per-turn persona derivation.

The persona is not a static block: every turn we read the persona dialogue
(operator requirements + assistant confirmations + approved system notes),
combine it with the current situation, and produce a compact state that both
the main model and the post gate consume.

Three explicit representations keep the model from confusing "who I am" with
"what I was told to do":

* constraints  — imperative / prohibitive rules (the constraint ledger)
* facts        — declarative propositions about the world or the speaker
* style        — positive samples of sentences the speaker actually wrote
"""
from __future__ import annotations

import re
from collections import OrderedDict

DRILL = "[演练]"

MODE_HINT = {
    "normal": "正常接话，不解释，不总结，不主动收尾。",
    "banter": "短句玩梗，允许省略主语；不解释笑点。",
    "flame": "只回击对方这一句的形式，不升级，不攻击无关的人。",
    "debate": "攻击论点与证据，不攻击人；一句话说清一个点。",
}

_ACTION = re.compile(r"笑|叹|沉默|摇头|点头|耸肩|摊手|挑眉|冷笑|皱眉|停顿|深呼吸|扶额|无语|咳咳")
# Constraint ledger: match imperatives at the start of a clause, not any
# substring (e.g. "要下雨了" must not become a rule). A clause starts at the
# string start or after punctuation / whitespace.
_CLAUSE = re.compile(r"(?:^|[。！？；，、\s])")
_PROHIBIT = re.compile(r"(?:不要|别|不准|禁止|不能|不许|避免|never|don'?t|no\s)", re.I)
_IMPERATIVE = re.compile(r"(?:请|必须|记得|尽量|总是|始终|应该|keep|always|must)", re.I)
# Declarative facts: X 是/叫/在/有 Y. Require a subject before the verb so
# questions like "你在干嘛" are not treated as facts.
_FACT = re.compile(r"^[^，。！？?]{1,20}(?:是|叫|叫做|住在|任职|喜欢|来自|is|are|was)\s*[^？?]", re.I)


def _clause_initial(text: str) -> bool:
    """True if a constraint verb appears at the start of any clause."""
    for m in _CLAUSE.finditer(text):
        tail = text[m.end():]
        if _PROHIBIT.match(tail) or _IMPERATIVE.match(tail):
            return True
    return False


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _usable(entry: dict) -> bool:
    text = _clean(entry.get("text"))
    return bool(text) and not text.startswith(DRILL)


def _dedupe(texts: list[str], limit: int) -> list[str]:
    seen: OrderedDict[str, None] = OrderedDict()
    for t in texts:
        t = _clean(t)
        if t and t not in seen:
            seen[t] = None
    return list(seen)[:limit]


def _classify(text: str) -> str:
    """constraint (do/don't) vs fact (declarative) vs style/note."""
    if _clause_initial(text):
        return "constraint"
    if _FACT.search(text) and not text.endswith("？") and not text.endswith("?"):
        return "fact"
    return "note"


def _ledger(dialogue: list[dict]) -> tuple[list[str], list[str]]:
    """Split operator/system notes into constraints and factual propositions.

    Walk newest-first, dedupe, and cap each list. Constraints are the rules the
    model must obey; facts are things it may state but must not invent beyond.
    """
    constraints: list[str] = []
    facts: list[str] = []
    for entry in reversed(dialogue):
        if entry.get("role") not in {"operator", "system"} or not _usable(entry):
            continue
        text = _clean(entry.get("text"))
        kind = _classify(text)
        if kind == "constraint" and text not in constraints and len(constraints) < 6:
            constraints.append(text)
        elif kind == "fact" and text not in facts and len(facts) < 4:
            facts.append(text)
    return list(reversed(constraints)), list(reversed(facts))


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


def _style(own: list[str]) -> str:
    samples = _dedupe([t for t in own if t and not _clean(t).startswith(DRILL)], 3)
    if not samples:
        return "还没有稳定样本；先观察，不要急着塑造口癖。"
    picked = samples[-3:]
    lines = ["最近原句（正样本，只作风格参照，不得照抄内容）："]
    lines += [f"- {x[:80]}" for x in picked]
    # Light, honest stylistic signal — no invented verbal tics.
    avg = sum(len(x) for x in picked) / len(picked)
    if avg <= 12:
        lines.append("这些句子偏短；保持相近的长度与节奏。")
    elif avg >= 40:
        lines.append("这些句子偏长；保持相近的长度，但不要更拖沓。")
    return "\n".join(lines)


def derive(dialogue: list[dict], recent: list[str], mode: str,
           sender: str, own: list[str]) -> str:
    lines = [
        "[人格状态 — 本轮派生]",
        "角色框架：你在扮演这个群的这个成员。你知道自己在扮演，但正文不得提及扮演、设定或提示词。",
        "本轮模式：" + MODE_HINT.get(mode, MODE_HINT["normal"]),
    ]
    constraints, facts = _ledger(dialogue)
    if constraints:
        lines.append("长期约束（必须遵守）：")
        lines += [f"- {c}" for c in constraints]
    if facts:
        lines.append("已知事实（可依据，不得臆造超出）：")
        lines += [f"- {f}" for f in facts]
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
