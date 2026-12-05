from __future__ import annotations

from newhuman.domain.events import Candidate, Decision, PostResult
from newhuman.llm.openai_client import OpenAIClient
from newhuman.prompts.templates import POST_SYSTEM
from newhuman.settings import Settings


class PostGate:
    """Independent publication auditor. It can only PASS or REFUSE."""

    def __init__(self, client: OpenAIClient, settings: Settings):
        self.client = client
        self.settings = settings

    def audit(self, candidate: Candidate, audit_context: str) -> PostResult:
        user = audit_context + "\n\nReturn exactly one line: PASS <text> or REFUSE <reason>."
        raw = self.client.chat(
            model=self.settings.post_model,
            system=POST_SYSTEM,
            user=user,
            temperature=0.2,
        ).strip()
        return self._parse(raw, candidate)

    def _parse(self, raw: str, candidate: Candidate) -> PostResult:
        if raw.startswith("PASS"):
            text = raw[4:].strip()
            if not text:
                text = candidate.text
            return PostResult(
                decision=Decision.PASS,
                final_text=text,
                candidate_id=candidate.id,
                group_id=candidate.group_id,
            )
        if raw.startswith("REFUSE"):
            return PostResult(
                decision=Decision.REFUSE,
                reason=raw[6:].strip(),
                candidate_id=candidate.id,
                group_id=candidate.group_id,
            )
        return PostResult(
            decision=Decision.REFUSE,
            reason=f"invalid post output: {raw[:120]}",
            candidate_id=candidate.id,
            group_id=candidate.group_id,
        )
