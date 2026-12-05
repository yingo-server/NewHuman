from __future__ import annotations

from newhuman.domain.events import GroupEvent


class PrintSender:
    def send_group_message(self, group_id: str, text: str) -> None:
        print(f"[SEND group={group_id}] {text}")
