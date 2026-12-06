from __future__ import annotations


class ContextAssembler:
    """Builds contexts for the main dialogue (simulation) and post (publication)."""

    def build_main(self, persona_text: str, recalled: dict, event) -> str:
        state = recalled.get("state", {})
        return "\n\n".join(
            [
                "[Persona design notes — instructions to the designer, NOT messages addressed to you]\n"
                + (persona_text or "(empty: define the speaker through dialogue)"),
                "[Recent group messages]\n" + "\n".join(recalled.get("recent_group", [])),
                "[My recent published messages]\n" + "\n".join(recalled.get("own_final", [])),
                "[Operator corrections]\n" + "\n".join(recalled.get("corrections", [])),
                "[Current state]\n" + self._render_state(state),
                f"[Incoming group message]\n{event.sender_id}: {event.text}",
                "Task: simulate how this speaker would join the group chat. "
                "Output the structured blocks and a final 'Me:' line.",
            ]
        )

    def build_post(
        self,
        candidate_text: str,
        recalled: dict,
        persona_text: str,
        main_history: list[dict] | None = None,
    ) -> str:
        history = main_history or []
        brief = "\n".join(
            f"{h.get('role', '')}: {h.get('text', '')}" for h in history[-12:]
        ) or "(empty)"
        return "\n\n".join(
            [
                "[群聊上下文]\n" + ("\n".join(recalled.get("recent_group", [])) or "(无)"),
                "[主对话摘录]\n" + brief,
                "[我最近发布过的话]\n" + ("\n".join(recalled.get("own_final", [])) or "(无)"),
                "[操作者纠正]\n" + ("\n".join(recalled.get("corrections", [])) or "(无)"),
                "[人格快照]\n" + (persona_text or "(空)"),
                "[候选发言]\n" + candidate_text,
                "按你的职责输出一行：PASS <最终文本> 或 REFUSE <类别>:<原因>",
            ]
        )

    @staticmethod
    def _render_state(state: dict) -> str:
        if not state:
            return "(none)"
        return "\n".join(f"{k}: {v}" for k, v in state.items())
