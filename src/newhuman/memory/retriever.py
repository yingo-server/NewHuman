from __future__ import annotations

from newhuman.memory.store import CorrectionMemory, OwnFinalMemory


class Retriever:
    """Layered recall: corrections > own published > persisted group chat."""

    def __init__(self, own: OwnFinalMemory, corrections: CorrectionMemory, repository):
        self.own = own
        self.corrections = corrections
        self.repository = repository

    def recall(self, group_id: str, limit: int = 12) -> dict:
        return {
            "corrections": self.corrections.active(group_id),
            "own_final": self.own.recent(group_id, limit),
            "recent_group": self.repository.recent_chat(group_id, limit),
        }
