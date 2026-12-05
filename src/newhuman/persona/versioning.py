from __future__ import annotations

from newhuman.domain.persona import Persona


def apply_simple_patch(persona: Persona, command: str) -> Persona:
    """Very small operator patch for M1. Later replaced by LLM-structured edit."""
    updated = persona.model_copy(deep=True)
    if "毒舌" in command or "sarcastic" in command.lower():
        updated.traits.append({"name": "sarcastic", "behavior": "reply with sharp humor"})
    if "别叫兄弟" in command:
        updated.flaws.append("does not call people brothers")
    updated.version += 1
    return updated
