from __future__ import annotations

from newhuman.domain.events import Candidate, Decision, PostResult
from newhuman.llm.openai_client import OpenAIClient
from newhuman.prompts.templates import POST_SYSTEM
from newhuman.settings import Settings


class PostGate:
    """Independent publication observer. It repairs quality issues and decides PASS/REFUSE."""

    def __init__(self, client: OpenAIClient, settings: Settings):
        self.client = client
        self.settings = settings

    def audit(self, candidate: Candidate, audit_context: str) -> PostResult:
        raw = self.client.chat(
            model=self.settings.post_model,
            system=POST_SYSTEM,
            user=audit_context + "\n\nReturn exactly one line.",
            temperature=0.1,
            thinking=self.settings.thinking_post,
        ).strip()
        return self._parse(raw, candidate)

    def _parse(self, raw: str, candidate: Candidate) -> PostResult:
        if raw.startswith("PASS"):
            text = raw[4:].strip() or candidate.text
            repair = "repair" if text != candidate.text else None
            return PostResult(
                decision=Decision.PASS,
                final_text=text,
                repair_type=repair,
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
