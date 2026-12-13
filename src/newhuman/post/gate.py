# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from newhuman.context import POST_SYSTEM
from newhuman.llm.client import LLMClient
from newhuman.settings import Settings

_MD = [
    (re.compile(r"```.*?```", re.S), ""),
    (re.compile(r"`([^`]*)`"), r"\1"),
    (re.compile(r"\*\*(.+?)\*\*", re.S), r"\1"),
    (re.compile(r"__(.+?)__", re.S), r"\1"),
    (re.compile(r"(?<!\*)\*(?!\*)([^*\n]+?)(?<!\*)\*(?!\*)"), r"\1"),
    (re.compile(r"^\s{0,3}#{1,6}\s*", re.M), ""),
    (re.compile(r"^\s*[-*+]\s+", re.M), ""),
    (re.compile(r"\[([^\]]+)\]\([^)]+\)"), r"\1"),
]


_STAGE_ACTION = re.compile(r"笑|叹|沉默|摇头|点头|耸肩|摊手|挑眉|冷笑|皱眉|停顿|深呼吸|扶额|无语|咳咳|动作|表情")
# Third-person subjects mean it is a description of someone, not the speaker's
# own stage direction — keep those parenthetical remarks.
_STAGE_OTHER = re.compile(r"[他她它]|他们|她们|它们|大家|别人|对方")


def _is_stage(inner: str) -> bool:
    return (len(inner) <= 6
            and bool(_STAGE_ACTION.search(inner))
            and not _STAGE_OTHER.search(inner))

def strip_stage(text: str) -> str:
    """Remove stage directions such as （叹气） or *耸肩* from a candidate.

    Only parenthesised spans that look like an action are removed; numbers and
    ordinary parenthetical remarks stay untouched.
    """
    out = text or ""
    out = re.sub(r"[（(]([^）)]{1,24})[）)]",
                 lambda m: "" if _is_stage(m.group(1)) else m.group(0), out)
    out = re.sub(r"【([^】]{1,16})】",
                 lambda m: "" if _is_stage(m.group(1)) else m.group(0), out)
    out = re.sub(r"(?<!\*)\*([^*\n]{1,24})\*(?!\*)",
                 lambda m: "" if _is_stage(m.group(1)) else m.group(0), out)
    return out

def normalize(text: str) -> str:
    out = strip_stage(text or "")
    out = re.sub(r"\*{2,}", "", out)
    for pattern, repl in _MD:
        out = pattern.sub(repl, out)
    out = re.sub(r"[ \t]+\n", "\n", out)
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out.strip()


# A reply shorter than this is never split: one short sentence reads as one
# message, and splitting it would look like a bot stuttering.
MIN_SEGMENT_CHARS = 35


def split_segments(text: str) -> list[str]:
    """Split a reply into messages.

    Under MIN_SEGMENT_CHARS the reply stays whole. Above it, split on blank
    lines first, then on sentence boundaries, merging pieces that are too short
    to stand alone.
    """
    text = (text or "").strip()
    if not text:
        return []
    if len(text) <= MIN_SEGMENT_CHARS:
        return [text]

    blocks = [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip()]
    if len(blocks) > 1:
        return _merge_short(blocks)

    pieces = [p.strip() for p in re.split(r"(?<=[。！？!?])\s*", text) if p.strip()]
    return _merge_short(pieces) if len(pieces) > 1 else [text]


def _merge_short(parts: list[str]) -> list[str]:
    out: list[str] = []
    for part in parts:
        if out and len(part) < 8:
            out[-1] = out[-1] + part
        else:
            out.append(part)
    return out


@dataclass
class PostResult:
    decision: str = "pass"
    final_text: str = ""
    segments: list[str] = field(default_factory=list)
    category: str = "normal"
    recurrence: str = "one_off"
    reason: str = ""
    memo: str = ""
    usage: dict = field(default_factory=lambda: {"input_tokens": 0, "output_tokens": 0})

    def __post_init__(self) -> None:
        if not self.segments and self.final_text:
            self.segments = split_segments(self.final_text)
        elif self.segments:
            self.final_text = "\n".join(self.segments)

    @property
    def publishable(self) -> bool:
        return self.decision in ("pass", "replace") and bool(self.segments)

    @property
    def needs_memo(self) -> bool:
        return self.recurrence == "systemic" and self.decision in ("replace", "refuse")


class PostGate:
    def __init__(self, client: LLMClient, settings: Settings):
        self.client = client
        self.settings = settings

    def _system(self) -> str:
        from newhuman.store.prompt_store import PromptStore

        return PromptStore(self.settings.prompt_dir).get(PromptStore.DEFAULT_POST, POST_SYSTEM)

    async def audit(self, raw_out: str, context: str) -> PostResult:
        data = await self.client.chat(
            model=self.settings.post_model,
            provider=getattr(self.settings, "post_provider", ""),
            system=self._system(),
            user=context,
            temperature=0.2,
            thinking=self.settings.thinking_post,
            max_tokens=self.settings.max_tokens_post,
        )
        result = self._parse(data["content"])
        if result.category == "not_speakable" and result.reason.startswith(("unparsable", "invalid json")):
            retry = await self.client.chat(
                model=self.settings.post_model,
                provider=getattr(self.settings, "post_provider", ""),
                system=self._system() + "\n\n你上一次的输出不是 JSON。这次只输出一个 JSON 对象，不要任何解释。",
                user=context,
                temperature=0.0,
                thinking="off",
                max_tokens=self.settings.max_tokens_post,
            )
            retry_result = self._parse(retry["content"])
            retry_result.usage = {
                "input_tokens": data.get("usage", {}).get("input_tokens", 0) + retry["usage"].get("input_tokens", 0),
                "output_tokens": data.get("usage", {}).get("output_tokens", 0) + retry["usage"].get("output_tokens", 0),
            }
            result = retry_result
        result.usage = result.usage if result.usage.get("input_tokens") else data.get("usage", result.usage)
        # A normal one-off should not be rewritten just because the gate likes
        # its own phrasing better; that is how a persona gets flattened.
        if (result.decision == "replace" and result.category == "normal"
                and result.recurrence == "one_off"):
            result.decision = "pass"
            result.final_text = normalize(raw_out)
            result.segments = split_segments(result.final_text)
            result.reason = "normal one-off: keep original"
        if result.publishable:
            segments = [normalize(s) for s in result.segments]
            segments = [s for s in segments if s]
            if not segments:
                result.decision = "refuse"
                result.category = "not_speakable"
                result.reason = "polished text empty"
                result.final_text = ""
                result.segments = []
            else:
                result.segments = segments
                result.final_text = "\n".join(segments)
        return result

    @staticmethod
    def _parse(text: str) -> PostResult:
        raw = (text or "").strip()
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw)
        start, end = raw.find("{"), raw.rfind("}")
        if start == -1 or end <= start:
            return PostResult(decision="refuse", category="not_speakable",
                              reason=f"unparsable post output: {raw[:80]}")
        try:
            data = json.loads(raw[start:end + 1])
        except Exception:
            return PostResult(decision="refuse", category="not_speakable",
                              reason=f"invalid json: {raw[:80]}")

        decision = str(data.get("decision", "refuse")).lower()
        if decision not in ("pass", "replace", "refuse"):
            decision = "refuse"
        category = str(data.get("category", "normal")).lower()
        if category not in ("normal", "identity", "injection", "off_topic", "not_speakable"):
            category = "normal"
        recurrence = str(data.get("recurrence", "one_off")).lower()
        if recurrence not in ("one_off", "systemic"):
            recurrence = "one_off"
        final = normalize(str(data.get("final_text", "") or ""))
        raw_segments = data.get("segments")
        segments = (
            [normalize(str(x)) for x in raw_segments if str(x).strip()]
            if isinstance(raw_segments, list)
            else split_segments(final)
        )
        segments = [s for s in segments if s]
        return PostResult(
            decision=decision,
            final_text=final or "\n".join(segments),
            segments=segments,
            category=category,
            recurrence=recurrence,
            reason=str(data.get("reason", "") or ""),
            memo=str(data.get("memo", "") or ""),
        )
