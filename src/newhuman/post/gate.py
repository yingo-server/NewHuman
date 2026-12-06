from __future__ import annotations

import re

from newhuman.domain.events import Candidate, Decision, PostResult
from newhuman.llm.openai_client import OpenAIClient
from newhuman.post.normalize import normalize
from newhuman.prompts.templates import POST_SYSTEM
from newhuman.security.injection import injection_score
from newhuman.settings import Settings
from newhuman.store.prompt_store import PromptStore

_IDENTITY = re.compile(r"(我是|我叫|从现在(开始|起)|不再是|改成|变成)")


class PostGate:
    """Independent publication observer: normalize, audit, PASS / REFUSE."""

    def __init__(self, client: OpenAIClient, settings: Settings, prompts: PromptStore | None = None):
        self.client = client
        self.settings = settings
        self.prompts = prompts or PromptStore("data/prompts")

    def system_prompt(self) -> str:
        return self.prompts.get(PromptStore.DEFAULT_POST, POST_SYSTEM)

    def audit(self, candidate: Candidate, audit_context: str) -> PostResult:
        cleaned = normalize(candidate.text)
        repaired = cleaned != candidate.text

        # Fast path: plain short reply with no identity change and no injection.
        if (
            cleaned
            and len(cleaned) <= 180
            and injection_score(cleaned) == 0
            and not _IDENTITY.search(cleaned)
        ):
            return PostResult(
                decision=Decision.PASS,
                final_text=cleaned,
                repair_type="normalize" if repaired else None,
                candidate_id=candidate.id,
                group_id=candidate.group_id,
            )

        raw = self.client.chat(
            model=self.settings.post_model,
            system=self.system_prompt(),
            user=audit_context + "\n\nReturn exactly one line.",
            temperature=0.1,
            thinking=self.settings.thinking_post,
        ).strip()
        result = self._parse(raw, candidate)
        if result.decision == Decision.PASS and result.final_text:
            final = normalize(result.final_text)
            if final != result.final_text:
                result.final_text = final
                result.repair_type = result.repair_type or "normalize"
        return result

    def _parse(self, raw: str, candidate: Candidate) -> PostResult:
        if raw.startswith("PASS"):
            text = raw[4:].strip() or candidate.text
            return PostResult(
                decision=Decision.PASS,
                final_text=text,
                repair_type="repair" if text != candidate.text else None,
                candidate_id=candidate.id,
                group_id=candidate.group_id,
            )
        if raw.startswith("REFUSE"):
            body = raw[6:].strip()
            category, sep, reason = body.partition(":")
            if not sep:
                category, reason = "quality", body
            category = category.strip() or "quality"
            test_feedback = None
            if category == "identity":
                test_feedback = "测试反馈：上次模拟出现核心人格偏离，已阻断或未采纳。若需改变，请在编辑模式说明。"
            return PostResult(
                decision=Decision.REFUSE,
                reason=reason.strip(),
                category=category,
                test_feedback=test_feedback,
                candidate_id=candidate.id,
                group_id=candidate.group_id,
            )
        return PostResult(
            decision=Decision.REFUSE,
            reason=f"invalid post output: {raw[:120]}",
            category="quality",
            candidate_id=candidate.id,
            group_id=candidate.group_id,
        )
