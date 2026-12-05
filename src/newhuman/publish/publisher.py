from __future__ import annotations

from newhuman.domain.events import PublishedMessage


class Publisher:
    """Publishes only PASS text. System messages are sent directly and never learned."""

    def __init__(self, sender, repository, memory):
        self.sender = sender
        self.repository = repository
        self.memory = memory

    def publish(self, result) -> PublishedMessage | None:
        if result.decision.value != "PASS" or not result.final_text:
            return None
        text = result.final_text
        self.sender.send_group_message(result.group_id, text)
        msg = PublishedMessage(
            group_id=result.group_id,
            text=text,
            candidate_id=result.candidate_id,
        )
        self.repository.append_published(msg)
        self.memory.append(msg)
        return msg

    def send_system(self, group_id: str, text: str) -> None:
        self.sender.send_group_message(group_id, text)
