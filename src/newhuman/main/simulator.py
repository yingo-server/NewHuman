from __future__ import annotations

from newhuman.domain.events import Candidate, GroupEvent
from newhuman.llm.openai_client import OpenAIClient
from newhuman.prompts.templates import MAIN_SYSTEM
from newhuman.settings import Settings


class Simulator:
    """Generates untrusted simulated material. It cannot publish."""

    def __init__(self, client: OpenAIClient, settings: Settings):
        self.client = client
        self.settings = settings

    def generate(self, context: str, event: GroupEvent) -> str:
        user = context + "\n\nGenerate the simulation now."
        return self.client.chat(
            model=self.settings.main_model,
            system=MAIN_SYSTEM,
            user=user,
            temperature=0.9,
        )


class Extractor:
    """Deterministic extraction from simulated material."""

    def extract(self, raw: str, event: GroupEvent) -> Candidate | None:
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
        return Candidate(group_id=event.group_id, text=line, raw_draft=raw, source_event=event)
