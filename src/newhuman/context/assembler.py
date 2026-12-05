from __future__ import annotations

class ContextAssembler:
    def build_main(self, persona_text: str, recalled: dict, event) -> str:
        blocks = [
            f"Persona:\n{persona_text}",
            "[Recent group messages]\n" + "\n".join(recalled.get("recent_group", [])),
            "[My recent published messages]\n" + "\n".join(recalled.get("own_final", [])),
            "[Active corrections]\n" + "\n".join(recalled.get("corrections", [])),
            "[Semantic memory]\n" + "\n".join(recalled.get("semantic", [])),
            "[Current incoming message]\n" + event.text,
        ]
        return "\n\n".join(blocks)

    def build_post(self, candidate_text: str, recalled: dict, persona_text: str) -> str:
        return "\n\n".join(
            [
                f"Candidate:\n{candidate_text}",
                "[Recent published messages]\n" + "\n".join(recalled.get("own_final", [])),
                "[Active corrections]\n" + "\n".join(recalled.get("corrections", [])),
                f"[Persona snapshot - read only]\n{persona_text}",
            ]
        )
