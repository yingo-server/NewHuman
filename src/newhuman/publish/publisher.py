from __future__ import annotations

from newhuman.domain.events import PublishedMessage


class Publisher:
    """Sends only post-approved text and records it as published."""

    def __init__(self, sender, repository, memory, embedding_memory=None, client=None):
        self.sender = sender
        self.repository = repository
        self.memory = memory
        self.embedding_memory = embedding_memory
        self.client = client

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
        if self.embedding_memory and self.client:
            emb = self.client.embed(text)
            self.embedding_memory.add(result.group_id, text, emb)
        return msg
