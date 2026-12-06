from __future__ import annotations

from newhuman.llm.openai_client import OpenAIClient
from newhuman.prompts.templates import MAIN_SYSTEM
from newhuman.settings import Settings


class Simulator:
    """Generates untrusted simulated material. It cannot publish."""

    def __init__(self, client: OpenAIClient, settings: Settings):
        self.client = client
        self.settings = settings

    def generate(self, context: str) -> dict:
        return self.client.chat_ex(
            model=self.settings.main_model,
            system=MAIN_SYSTEM,
            user=context,
            temperature=0.9,
            thinking=self.settings.thinking_main,
            max_tokens=self.settings.max_tokens_main,
        )


class Extractor:
    """Deterministic extraction from simulated material."""

    @staticmethod
    def extract(raw: str, group_id: str):
        from newhuman.domain.events import Candidate

        line = None
        for raw_line in raw.splitlines():
            stripped = raw_line.strip()
            if stripped.startswith("Me:"):
                line = stripped[3:].strip()
        if not line or line in {"<pass>", "[pass]", "pass"}:
            return None
        for forbidden in ("【", "↳", "本次模拟", "注入参数", "心情：", "耐心："):
            if forbidden in line:
                return None
        return Candidate(group_id=group_id, text=line, raw_draft=raw)
