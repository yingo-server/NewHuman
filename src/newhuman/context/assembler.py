from __future__ import annotations

from newhuman.domain.events import EventKind
from newhuman.prompts.templates import render_persona


class ContextAssembler:
    """Builds a simulation-testing context for the main dialogue.

    The main dialogue is a prompt author/tester. It never sees publication semantics.
    """

    def build_main(self, persona_text: str, recalled: dict, event) -> str:
        state = recalled.get("state", {})
        return "\n\n".join(
            [
                "[Persona design notes — instructions to the designer, NOT messages addressed to you]\n" + (persona_text or "(empty: define the speaker through dialogue)"),
                "[Recent group messages]\n" + "\n".join(recalled.get("recent_group", [])),
                "[Previously published examples]\n" + "\n".join(recalled.get("own_final", [])),
                "[Operator corrections]\n" + "\n".join(recalled.get("corrections", [])),
                "[Current state]\n" + self._render_state(state),
                f"[Incoming group message]\n{event.sender_id}: {event.text}",
                "Task: simulate how this speaker would join the group chat. "
                "Do not write explanations. Output the structured simulation blocks and a final 'Me:' line.",
            ]
        )

    def build_post(self, candidate_text: str, recalled: dict, persona_text: str) -> str:
        return "\n\n".join(
            [
                f"[Candidate]\n{candidate_text}",
                "[Recent published messages]\n" + "\n".join(recalled.get("own_final", [])),
                "[Operator corrections]\n" + "\n".join(recalled.get("corrections", [])),
                f"[Working brief snapshot - read only]\n{persona_text}",
            ]
        )

    @staticmethod
    def _render_state(state: dict) -> str:
        if not state:
            return "(none)"
        return "\n".join(f"{k}: {v}" for k, v in state.items())
