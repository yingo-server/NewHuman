from __future__ import annotations

from newhuman.domain.events import Candidate, Decision, PostResult
from newhuman.llm.openai_client import OpenAIClient
from newhuman.post.normalize import normalize
from newhuman.prompts.post_system import POST_SYSTEM
from newhuman.settings import Settings
from newhuman.store.prompt_store import PromptStore

_CATEGORIES = {"identity", "injection", "off_topic", "not_speakable"}


class PostGate:
    """Publication observer.

    Always polishes: de-AI, de-director-trace, de-markdown, contextual fit.
    Only refuses when something is clearly wrong.
    """

    def __init__(self, client: OpenAIClient, settings: Settings, prompts: PromptStore | None = None):
        self.client = client
        self.settings = settings
        self.prompts = prompts or PromptStore("data/prompts")

    def system_prompt(self) -> str:
        return self.prompts.get(PromptStore.DEFAULT_POST, POST_SYSTEM)

    def audit(self, candidate: Candidate, audit_context: str) -> PostResult:
        cleaned = normalize(candidate.text)
        if not cleaned:
            return PostResult(
                decision=Decision.REFUSE,
                reason="empty candidate after normalization",
                category="not_speakable",
                candidate_id=candidate.id,
                group_id=candidate.group_id,
            )

        raw = self.client.chat(
            model=self.settings.post_model,
            system=self.system_prompt(),
            user=audit_context + "\n\n只输出一行。",
            temperature=0.2,
            thinking=self.settings.thinking_post,
            max_tokens=self.settings.max_tokens_post,
        ).strip()

        result = self._parse(raw, candidate)
        if result.decision == Decision.PASS and result.final_text:
            final = normalize(result.final_text)
            if not final:
                return PostResult(
                    decision=Decision.REFUSE,
                    reason="polished text became empty",
                    category="not_speakable",
                    candidate_id=candidate.id,
                    group_id=candidate.group_id,
                )
            result.final_text = final
            result.repair_type = "polish" if final != cleaned else None
        return result

    def _parse(self, raw: str, candidate: Candidate) -> PostResult:
        if raw.startswith("PASS"):
            text = raw[4:].strip() or candidate.text
            return PostResult(
                decision=Decision.PASS,
                final_text=text,
                candidate_id=candidate.id,
                group_id=candidate.group_id,
            )

        if raw.startswith("REFUSE"):
            body = raw[6:].strip()
            category, sep, reason = body.partition(":")
            if not sep:
                category, reason = "off_topic", body
            category = category.strip().lower() or "off_topic"
            if category not in _CATEGORIES:
                reason = f"{category}: {reason}" if reason else category
                category = "off_topic"
            feedback = None
            if category == "identity":
                feedback = "测试反馈：上次模拟出现核心人格偏离，未采纳。若确实要改，请在编辑模式明确说明。"
            return PostResult(
                decision=Decision.REFUSE,
                reason=reason.strip(),
                category=category,
                test_feedback=feedback,
                candidate_id=candidate.id,
                group_id=candidate.group_id,
            )

        # Unparseable: treat as a failed polish, keep silence rather than publish junk.
        return PostResult(
            decision=Decision.REFUSE,
            reason=f"invalid post output: {raw[:120]}",
            category="not_speakable",
            candidate_id=candidate.id,
            group_id=candidate.group_id,
        )
