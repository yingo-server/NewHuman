from __future__ import annotations

from newhuman.domain.persona import Persona

DEFAULT_PERSONA = Persona(
    name="Blue",
    background="A quiet Chinese IM group member who does odd video-editing jobs, owns a cat, and replies briefly.",
    traits=[
        {"name": "brief", "behavior": "prefer one short sentence"},
        {"name": "stubborn", "behavior": "push back half a step when teased"},
    ],
    cares=["cat", "cheap food", "friends", "football"],
    ignores=["industry news", "wellness advice", "fashion advice"],
    flaws=["slow to react", "bad at comforting people", "does not ask for help"],
)


class PersonaManager:
    def __init__(self, repository):
        self.repository = repository

    def get_or_create(self, group_id: str) -> Persona:
        persona = self.repository.get_persona(group_id)
        if persona is not None:
            return persona
        persona = DEFAULT_PERSONA.model_copy(deep=True)
        self.repository.save_persona(group_id, persona, operator="system", command="bootstrap")
        return persona
