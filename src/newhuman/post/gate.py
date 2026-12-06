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


def normalize(text: str) -> str:
    out = text or ""
    for pattern, repl in _MD:
        out = pattern.sub(repl, out)
    out = re.sub(r"[ \t]+\n", "\n", out)
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out.strip()


@dataclass
class PostResult:
    decision: str = "pass"
    final_text: str = ""
    category: str = "normal"
    recurrence: str = "one_off"
    reason: str = ""
    memo: str = ""
    usage: dict = field(default_factory=lambda: {"input_tokens": 0, "output_tokens": 0})

    @property
    def publishable(self) -> bool:
        return self.decision in ("pass", "replace") and bool(self.final_text)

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

    async def audit(self, group_id: str, raw_out: str, context: str) -> PostResult:
        data = await self.client.chat(
            model=self.settings.post_model,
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
        if result.publishable:
            cleaned = normalize(result.final_text)
            if not cleaned:
                result.decision = "refuse"
                result.category = "not_speakable"
                result.reason = "polished text empty"
                result.final_text = ""
            else:
                result.final_text = cleaned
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
        return PostResult(
            decision=decision,
            final_text=normalize(str(data.get("final_text", "") or "")),
            category=category,
            recurrence=recurrence,
            reason=str(data.get("reason", "") or ""),
            memo=str(data.get("memo", "") or ""),
        )
