from __future__ import annotations

from newhuman.domain.events import PublishedMessage
from newhuman.domain.persona import Persona


class PersonaManager:
    def __init__(self, repository):
        self.repository = repository

    def default_persona(self) -> Persona:
        return Persona(
            name="Blue",
            background="A quiet Chinese IM group member who does odd video-editing jobs, owns a cat, and replies briefly.",
            traits=[],
            cares=["cat", "cheap food", "friends"],
            ignores=["industry news", "wellness advice"],
            flaws=["slow to react", "bad at comforting people"],
        )

    def get_or_create(self, group_id: str) -> Persona:
        persona = self.repository.get_persona(group_id)
        if persona is not None:
            return persona
        persona = self.default_persona()
        self.repository.save_persona(group_id, persona, operator="system", command="bootstrap")
        return persona
